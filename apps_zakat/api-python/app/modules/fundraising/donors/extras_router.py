"""Endpoint tambahan donatur (grup 010): Generate NPWZ, histori transaksi, non aktivasi.

Router terpisah dari `router.py` (CRUD donatur, diubah grup 011)."""

from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse, Response

from app.modules.distribution.scope_guard import DONOR, in_scope, not_found
from app.modules.fundraising.donors import history_service, inactivation_service, npwz_service
from app.modules.fundraising.donors.extras_common import ServiceError
from app.modules.fundraising.donors.extras_schema import GenerateNpwzBody, InactivationProcessBody
from app.shared.actor import MissingIdentityError
from app.shared.db import ping
from app.shared.errors import safe_error
from app.shared.response import err, ok
from app.shared.scope import ScopeBranch

router = APIRouter(prefix='/fundraising/donors', tags=['fundraising-donor-extras'])

_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


def _fail(e: Exception) -> JSONResponse:
    if isinstance(e, ServiceError):
        return JSONResponse(status_code=e.status, content=err(e.code, e.message))
    if isinstance(e, MissingIdentityError):
        return JSONResponse(status_code=400, content=err('VALIDATION_ERROR', str(e)))
    return JSONResponse(status_code=500, content=err('INTERNAL_ERROR', safe_error(e)))


async def _db_down() -> JSONResponse | None:
    if not await ping():
        return JSONResponse(status_code=503, content=err('DB_UNAVAILABLE', 'Database not ready'))
    return None


# ── Generate NPWZ ─────────────────────────────────────────────────────────────

async def _generate(donor_id: int, body: GenerateNpwzBody, scope_branch: str | None, donor_type: str):
    if (down := await _db_down()):
        return down
    if not await in_scope(DONOR, donor_id, scope_branch):
        return not_found('Donatur tidak ditemukan')
    try:
        result = await npwz_service.generate_npwz(
            donor_id, donor_type=donor_type, force=body.force,
            scope_branch=scope_branch, actor_id=body.user_id,
        )
        return ok(result)
    except Exception as e:
        return _fail(e)


@router.post('/individual/{donor_id}/generate-npwz')
async def generate_npwz_individual(donor_id: int, body: GenerateNpwzBody, scope_branch: ScopeBranch = None):
    return await _generate(donor_id, body, scope_branch, 'individual')


@router.post('/corporate/{donor_id}/generate-npwz')
async def generate_npwz_corporate(donor_id: int, body: GenerateNpwzBody, scope_branch: ScopeBranch = None):
    return await _generate(donor_id, body, scope_branch, 'corporate')


# ── Histori transaksi donatur ─────────────────────────────────────────────────

@router.get('/lookup/search')
async def search_donors(q: str = Query(default=''), scope_branch: ScopeBranch = None):
    if (down := await _db_down()):
        return down
    try:
        return ok({'rows': await history_service.search_donors(q, scope_branch)})
    except Exception as e:
        return _fail(e)


@router.get('/{donor_id}/transactions')
async def donor_transactions(
    donor_id: int,
    begin: str | None = Query(default=None),
    end: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    scope_branch: ScopeBranch = None,
):
    if (down := await _db_down()):
        return down
    if not await in_scope(DONOR, donor_id, scope_branch):
        return not_found('Donatur tidak ditemukan')
    try:
        if not begin or not end:
            raise ServiceError(422, 'VALIDATION_ERROR', 'Parameter begin dan end wajib diisi')
        donor = await history_service.get_donor_header(donor_id, scope_branch)
        if not donor:
            return not_found('Donatur tidak ditemukan')
        result = await history_service.list_transactions(donor_id, begin, end, page, page_size, scope_branch)
        return ok({'donor': donor, **result})
    except Exception as e:
        return _fail(e)


@router.get('/{donor_id}/transactions/export.xlsx')
async def donor_transactions_export(
    donor_id: int,
    begin: str | None = Query(default=None),
    end: str | None = Query(default=None),
    scope_branch: ScopeBranch = None,
):
    if (down := await _db_down()):
        return down
    if not await in_scope(DONOR, donor_id, scope_branch):
        return not_found('Donatur tidak ditemukan')
    try:
        if not begin or not end:
            raise ServiceError(422, 'VALIDATION_ERROR', 'Parameter begin dan end wajib diisi')
        donor = await history_service.get_donor_header(donor_id, scope_branch)
        if not donor:
            return not_found('Donatur tidak ditemukan')
        rows = await history_service.export_rows(donor_id, begin, end, scope_branch)
        content = history_service.build_xlsx(donor, begin, end, rows)
    except Exception as e:
        return _fail(e)
    return Response(
        content=content, media_type=_XLSX,
        headers={'Content-Disposition': f'attachment; filename="histori-donatur-{donor_id}.xlsx"'},
    )


# ── Non aktivasi donatur ──────────────────────────────────────────────────────

@router.get('/inactivation/candidates')
async def inactivation_candidates(
    cutoff_date: str = Query(...),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    scope_branch: ScopeBranch = None,
):
    if (down := await _db_down()):
        return down
    try:
        return ok(await inactivation_service.list_candidates(cutoff_date, page, page_size, scope_branch))
    except Exception as e:
        return _fail(e)


@router.get('/inactivation/candidates/export.xlsx')
async def inactivation_candidates_export(cutoff_date: str = Query(...), scope_branch: ScopeBranch = None):
    if (down := await _db_down()):
        return down
    try:
        rows = await inactivation_service.export_candidates(cutoff_date, scope_branch)
        if not rows:
            return JSONResponse(
                status_code=404,
                content=err('NOT_FOUND', 'Tidak ada data laporan untuk batas tanggal tersebut'),
            )
        content = inactivation_service.build_xlsx(cutoff_date, rows)
    except Exception as e:
        return _fail(e)
    return Response(
        content=content, media_type=_XLSX,
        headers={'Content-Disposition': 'attachment; filename="non-aktivasi-donatur.xlsx"'},
    )


@router.post('/inactivation/process')
async def inactivation_process(body: InactivationProcessBody, scope_branch: ScopeBranch = None):
    if (down := await _db_down()):
        return down
    try:
        return ok(await inactivation_service.process_inactivation(
            body.cutoff_date, body.expected_count, scope_branch, body.user_id,
        ))
    except Exception as e:
        return _fail(e)
