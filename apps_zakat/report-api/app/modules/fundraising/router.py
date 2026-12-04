"""Fundraising reports router — 8 laporan penghimpunan (JSON paged + export.xlsx) + 2 lookup.

Prefix `/api/fundraising/report`. Parameter `branch` hanya datang dari BFF (hasil _resolve_branch; user single
terkunci). Validasi param → 422 VALIDATION_ERROR; data acuan tak ada → 404 NOT_FOUND; ekspor > CAP → 422 REPORT_TOO_LARGE.
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime
from typing import Awaitable, Callable

from fastapi import APIRouter, Query, Response
from fastapi.responses import JSONResponse

from app.modules.fundraising import service as svc
from app.modules.fundraising.export import (
    build_collection_target_xlsx,
    build_donor_data_xlsx,
    build_donor_transaction_xlsx,
    build_hc_recap_xlsx,
    build_hc_upload_xlsx,
    build_marketer_data_xlsx,
    build_marketer_target_xlsx,
    build_top_donor_xlsx,
    period_label,
)
from app.modules.fundraising.service import CAP
from app.shared.response import err, ok

router = APIRouter(prefix="/fundraising/report", tags=["fundraising-report"])

_DB_UNAVAILABLE = err("DB_UNAVAILABLE", "Database tidak tersedia")
_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


async def _run(fn: Callable[[], Awaitable[Response | JSONResponse | dict]]):
    """Jalankan handler; terjemahkan error domain ke envelope JSON."""
    try:
        return await fn()
    except svc.ReportParamError as e:
        return JSONResponse(status_code=422, content=err("VALIDATION_ERROR", str(e)))
    except svc.ReportNotFound as e:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", str(e)))
    except svc.ReportTooLarge as e:
        return JSONResponse(status_code=422, content=err("REPORT_TOO_LARGE", str(e)))


def _paged(data: dict | None):
    if data is None:
        return JSONResponse(status_code=503, content=_DB_UNAVAILABLE)
    return ok(data)


def _xlsx(content: bytes, name: str) -> Response:
    filename = f"fundraising-{name}-{datetime.now():%Y%m%d-%H%M%S}.xlsx"
    return Response(content=content, media_type=_XLSX_MIME,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _blabel(branch: str | None) -> str:
    return branch or "Semua"


def _ensure_cap(total: int) -> None:
    if total > CAP:
        raise svc.ReportTooLarge(total)


def _join_label(jf: date | None, jt: date | None) -> str:
    return period_label(jf.isoformat(), jt.isoformat()) if jf and jt else "Seluruhnya"


# ── B1. Data Donatur ─────────────────────────────────────────────────────────

def _donor_filters(donor_type, join_date_from, join_date_to):
    dt = svc.validate_choice(donor_type, svc.DONOR_TYPES, "Jenis donatur")
    svc.validate_optional_range(join_date_from, join_date_to)
    return dt


@router.get("/donor-data")
async def donor_data(
    donor_type: str | None = Query(default=None),
    join_date_from: date | None = Query(default=None),
    join_date_to: date | None = Query(default=None),
    branch: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    async def go():
        dt = _donor_filters(donor_type, join_date_from, join_date_to)
        return _paged(await svc.donor_data_page(dt, join_date_from, join_date_to, page, page_size, branch=branch))
    return await _run(go)


@router.get("/donor-data/export.xlsx")
async def donor_data_export(
    donor_type: str | None = Query(default=None),
    join_date_from: date | None = Query(default=None),
    join_date_to: date | None = Query(default=None),
    branch: str | None = Query(default=None),
):
    async def go():
        dt = _donor_filters(donor_type, join_date_from, join_date_to)
        _ensure_cap(await svc.donor_data_count(dt, join_date_from, join_date_to, branch))
        rows = await svc.donor_data_rows(dt, join_date_from, join_date_to, branch)
        type_label = {"I": "INDIVIDU", "C": "KORPORAT"}.get(dt or "", "Korporat dan Individu")
        xlsx = await asyncio.to_thread(
            build_donor_data_xlsx, rows, type_label, _join_label(join_date_from, join_date_to), _blabel(branch))
        return _xlsx(xlsx, "donor-data")
    return await _run(go)


# ── B2. Top Donatur ──────────────────────────────────────────────────────────

@router.get("/top-donor")
async def top_donor(
    date_from: date = Query(...),
    date_to: date = Query(...),
    limit: int | None = Query(default=None, ge=1, le=1000),
    branch: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    async def go():
        svc.validate_range(date_from, date_to)
        return _paged(await svc.top_donor_page(date_from, date_to, page, page_size, branch=branch, limit=limit))
    return await _run(go)


@router.get("/top-donor/export.xlsx")
async def top_donor_export(
    date_from: date = Query(...),
    date_to: date = Query(...),
    limit: int | None = Query(default=None, ge=1, le=1000),
    branch: str | None = Query(default=None),
):
    async def go():
        svc.validate_range(date_from, date_to)
        _ensure_cap(await svc.top_donor_count(date_from, date_to, branch, limit))
        rows = await svc.top_donor_rows(date_from, date_to, branch, limit)
        xlsx = await asyncio.to_thread(
            build_top_donor_xlsx, rows, period_label(date_from.isoformat(), date_to.isoformat()), _blabel(branch))
        return _xlsx(xlsx, "top-donor")
    return await _run(go)


# ── B3. Transaksi Per Donatur ────────────────────────────────────────────────

@router.get("/donor-transaction")
async def donor_transaction(
    date_from: date = Query(...),
    date_to: date = Query(...),
    donor_id: int | None = Query(default=None, ge=1),
    branch: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    async def go():
        svc.validate_range(date_from, date_to)
        return _paged(await svc.donor_transaction_page(date_from, date_to, donor_id, page, page_size, branch=branch))
    return await _run(go)


@router.get("/donor-transaction/export.xlsx")
async def donor_transaction_export(
    date_from: date = Query(...),
    date_to: date = Query(...),
    donor_id: int | None = Query(default=None, ge=1),
    branch: str | None = Query(default=None),
):
    async def go():
        svc.validate_range(date_from, date_to)
        _ensure_cap(await svc.donor_transaction_count(date_from, date_to, donor_id, branch))
        rows = await svc.donor_transaction_rows(date_from, date_to, donor_id, branch)
        summary = await svc.donor_transaction_summary(date_from, date_to, donor_id, branch)
        xlsx = await asyncio.to_thread(
            build_donor_transaction_xlsx, rows, summary,
            period_label(date_from.isoformat(), date_to.isoformat()), _blabel(branch))
        return _xlsx(xlsx, "donor-transaction")
    return await _run(go)


@router.get("/lookup/donors")
async def lookup_donors(
    q: str = Query(..., min_length=1, max_length=100),
    branch: str | None = Query(default=None),
):
    async def go():
        return ok(await svc.lookup_donors(q, branch=branch))
    return await _run(go)


# ── B4. Target Penghimpunan ──────────────────────────────────────────────────

@router.get("/collection-target")
async def collection_target(
    year: int = Query(..., ge=2000, le=2100),
    branch: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    async def go():
        data = await svc.collection_target_data(year, branch=branch)
        if data is None:
            return JSONResponse(status_code=503, content=_DB_UNAVAILABLE)
        start = (page - 1) * page_size
        return ok({**data, "rows": data["rows"][start:start + page_size], "page": page, "page_size": page_size, "capped": False})
    return await _run(go)


@router.get("/collection-target/export.xlsx")
async def collection_target_export(
    year: int = Query(..., ge=2000, le=2100),
    branch: str | None = Query(default=None),
):
    async def go():
        data = await svc.collection_target_data(year, branch=branch)
        if data is None:
            return JSONResponse(status_code=503, content=_DB_UNAVAILABLE)
        xlsx = await asyncio.to_thread(build_collection_target_xlsx, data, _blabel(branch))
        return _xlsx(xlsx, "collection-target")
    return await _run(go)


# ── B5. Upload Data Human Capital ────────────────────────────────────────────

@router.get("/hc-upload")
async def hc_upload(
    batch_id: int = Query(..., ge=1),
    tab: str | None = Query(default=None),
    branch: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    async def go():
        if tab is not None and tab not in svc.HC_TABS:
            raise svc.ReportParamError(f"tab tidak valid (pilihan: {', '.join(svc.HC_TABS)})")
        return _paged(await svc.hc_upload_page(batch_id, page, page_size, branch=branch, tab=tab))
    return await _run(go)


@router.get("/hc-upload/export.xlsx")
async def hc_upload_export(
    batch_id: int = Query(..., ge=1),
    branch: str | None = Query(default=None),
):
    async def go():
        batch = await svc.hc_batch_header(batch_id)
        for t in svc.HC_TABS:
            _ensure_cap(await svc.hc_list_count(t, batch_id, branch))
        lists = {t: await svc.hc_list_rows(t, batch_id, branch) for t in svc.HC_TABS}
        summary = await svc.hc_donation_summary(batch_id, branch)
        xlsx = await asyncio.to_thread(
            build_hc_upload_xlsx, batch, lists["donation_rows"], lists["new_donors"],
            lists["resigned_donors"], lists["not_yet_si"], summary, _blabel(branch))
        return _xlsx(xlsx, "hc-upload")
    return await _run(go)


@router.get("/lookup/hc-batches")
async def lookup_hc_batches():
    async def go():
        data = await svc.lookup_hc_batches()
        if data is None:
            return JSONResponse(status_code=503, content=_DB_UNAVAILABLE)
        return ok(data)
    return await _run(go)


# ── B6. Rekap Data Human Capital ─────────────────────────────────────────────

@router.get("/hc-recap")
async def hc_recap(
    date_from: date = Query(...),
    date_to: date = Query(...),
    branch: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    async def go():
        svc.validate_range(date_from, date_to)
        return _paged(await svc.hc_recap_page(date_from, date_to, page, page_size, branch=branch))
    return await _run(go)


@router.get("/hc-recap/export.xlsx")
async def hc_recap_export(
    date_from: date = Query(...),
    date_to: date = Query(...),
    branch: str | None = Query(default=None),
):
    async def go():
        svc.validate_range(date_from, date_to)
        _ensure_cap(await svc.hc_recap_count(date_from, date_to, branch))
        rows = await svc.hc_recap_rows(date_from, date_to, branch)
        summary = await svc.hc_recap_summary(date_from, date_to, branch)
        xlsx = await asyncio.to_thread(
            build_hc_recap_xlsx, rows, summary, period_label(date_from.isoformat(), date_to.isoformat()), _blabel(branch))
        return _xlsx(xlsx, "hc-recap")
    return await _run(go)


# ── B7. Data ZIS Account Manager ─────────────────────────────────────────────

def _marketer_filters(marketer_type, join_date_from, join_date_to) -> str:
    mt = svc.validate_choice(marketer_type, svc.MARKETER_TYPES, "Jenis ZIS Account Manager", required=True)
    svc.validate_optional_range(join_date_from, join_date_to)
    return mt  # type: ignore[return-value]


@router.get("/marketer-data")
async def marketer_data(
    marketer_type: str = Query(...),
    join_date_from: date | None = Query(default=None),
    join_date_to: date | None = Query(default=None),
    branch: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    async def go():
        mt = _marketer_filters(marketer_type, join_date_from, join_date_to)
        return _paged(await svc.marketer_data_page(mt, join_date_from, join_date_to, page, page_size, branch=branch))
    return await _run(go)


@router.get("/marketer-data/export.xlsx")
async def marketer_data_export(
    marketer_type: str = Query(...),
    join_date_from: date | None = Query(default=None),
    join_date_to: date | None = Query(default=None),
    branch: str | None = Query(default=None),
):
    async def go():
        mt = _marketer_filters(marketer_type, join_date_from, join_date_to)
        _ensure_cap(await svc.marketer_data_count(mt, join_date_from, join_date_to, branch))
        rows = await svc.marketer_data_rows(mt, join_date_from, join_date_to, branch)
        xlsx = await asyncio.to_thread(
            build_marketer_data_xlsx, rows, svc.MARKETER_TYPE_LABEL[mt],
            _join_label(join_date_from, join_date_to), _blabel(branch))
        return _xlsx(xlsx, "marketer-data")
    return await _run(go)


# ── B8. Target ZIS Account Manager ───────────────────────────────────────────

@router.get("/marketer-target")
async def marketer_target(
    year: int = Query(..., ge=2000, le=2100),
    branch: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    async def go():
        return _paged(await svc.marketer_target_page(year, page, page_size, branch=branch))
    return await _run(go)


@router.get("/marketer-target/export.xlsx")
async def marketer_target_export(
    year: int = Query(..., ge=2000, le=2100),
    branch: str | None = Query(default=None),
):
    async def go():
        _ensure_cap(await svc.marketer_target_count(year, branch))
        rows = await svc.marketer_target_rows(year, branch)
        summary = await svc.marketer_target_summary(year, branch)
        xlsx = await asyncio.to_thread(build_marketer_target_xlsx, rows, summary, year, _blabel(branch))
        return _xlsx(xlsx, "marketer-target")
    return await _run(go)
