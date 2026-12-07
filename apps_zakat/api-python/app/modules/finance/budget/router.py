from __future__ import annotations

import asyncio

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse, Response

from app.modules.finance.budget import service
from app.modules.finance.budget.export import build_summary_xlsx
from app.modules.finance.budget.template import build_template
from app.modules.finance.budget.schema import (
    BudgetEditRequest,
    BudgetImportRequest,
    BudgetMasterItemRequest,
    BudgetNewRequest,
    BudgetReviseRequest,
)

from app.shared.db import ping
from app.shared.response import err, ok
from app.shared.errors import safe_error
from app.shared.scope import ScopeBranch


def _not_found(what: str = "Budget") -> JSONResponse:
    """Data tidak ada ATAU di luar scope branch — sama-sama 404 (tidak bocorkan keberadaan)."""
    return JSONResponse(status_code=404, content=err("NOT_FOUND", f"{what} tidak ditemukan"))


router = APIRouter(prefix="/finance/budget", tags=["budget"])


# ── Lookups ───────────────────────────────────────────────────────────────────

@router.get("/owners")
async def list_budget_owners(
    include_parent: bool = Query(default=False),
):
    if not await ping():
        return JSONResponse(
            status_code=503,
            content=err("DB_UNAVAILABLE", "Database connection not ready"),
        )
    data = await service.get_budget_owners(include_parent=include_parent)
    return ok({"data": [item.model_dump() for item in data]})


@router.get("/periods")
async def list_budget_periods():
    if not await ping():
        return JSONResponse(
            status_code=503,
            content=err("DB_UNAVAILABLE", "Database connection not ready"),
        )
    data = await service.get_budget_periods()
    return ok({"data": [item.model_dump() for item in data]})


@router.get("/periods/{owner_id}")
async def list_periods_for_owner(
    owner_id: int,
    branch_code: str | None = Query(default=None),
):
    if not await ping():
        return JSONResponse(
            status_code=503,
            content=err("DB_UNAVAILABLE", "Database connection not ready"),
        )
    data = await service.get_budget_periods_for_owner(owner_id, branch_code or "")
    return ok({"data": [item.model_dump() for item in data]})


# ── Summary per Owner ─────────────────────────────────────────────────────────

@router.get("/summary")
async def get_budget_summary(
    period_id: int = Query(...),
    branch_code: str | None = Query(default=None),
):
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database not ready"))
    data = await service.get_budget_owner_summary(period_id, branch_code or "")
    return ok(data.model_dump())


@router.get("/summary/export.xlsx")
async def export_budget_summary(
    period_id: int = Query(...),
    branch_code: str | None = Query(default=None),
):
    """Export Inquiry Anggaran (Ringkasan per pemilik + Rincian per item) satu tahun."""
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database not ready"))
    summary, items = await asyncio.gather(
        service.get_budget_owner_summary(period_id, branch_code or ""),
        service.list_budget_items_for_export(period_id, branch_code or ""),
    )
    if not summary.period_value:
        raise HTTPException(status_code=404, detail="Tahun anggaran tidak ditemukan")
    branch_label = f"Cabang {branch_code}" if branch_code else "Semua cabang"
    xlsx = await asyncio.to_thread(build_summary_xlsx, summary, items, branch_label)
    fname = f"inquiry-anggaran-{summary.period_value}.xlsx"
    return Response(
        content=xlsx,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ── List ───────────────────────────────────────────────────────────────────────

@router.get("")
async def list_budgets(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=500),
    owner_id: int | None = Query(default=None),
    period_id: int | None = Query(default=None),
    branch_code: str | None = Query(default=None),
):
    if not await ping():
        return JSONResponse(
            status_code=503,
            content=err("DB_UNAVAILABLE", "Database connection not ready"),
        )
    data = await service.list_budgets(
        page=page,
        limit=limit,
        owner_id=owner_id,
        period_id=period_id,
        branch_code=branch_code,
    )
    return ok(data.model_dump())


# ── Detail ────────────────────────────────────────────────────────────────────

@router.get("/{budget_id}")
async def get_budget_detail(budget_id: int, scope_branch: ScopeBranch = None):
    if not await ping():
        return JSONResponse(
            status_code=503,
            content=err("DB_UNAVAILABLE", "Database connection not ready"),
        )
    data = await service.get_budget_detail(budget_id, scope_branch=scope_branch)
    if data is None:
        return _not_found()
    return ok(data.model_dump())


# ── Create / Edit (maker-checker) ─────────────────────────────────────────────
# Tidak ada endpoint tulis langsung: anggaran baru (TRANS038) & edit (TRANS037) menjadi
# submission otorisasi `budget` / `budget_update`; data ditulis dispatcher setelah approve.


def _submit_error(e: Exception) -> JSONResponse:
    if isinstance(e, HTTPException):
        code = getattr(e, "code", None) or "ERROR"
        details = {"budget_ids": e.budget_ids} if isinstance(e, service.BudgetOnHoldError) else None
        return JSONResponse(status_code=e.status_code, content=err(code, str(e.detail), details=details))
    return JSONResponse(status_code=422, content=err("VALIDATION_ERROR", safe_error(e)))


@router.post("/submit")
async def submit_create_budget(
    payload: BudgetNewRequest,
    branch_code: str = Query(...),
    user_id: str = Query(...),
):
    """Validasi lalu buat submission otorisasi `budget` (PENDING)."""
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database connection not ready"))
    try:
        result = await service.submit_create(payload, branch_code, user_id)
    except (ValueError, HTTPException) as e:
        return _submit_error(e)
    return ok({**result, "entity_type": service.CREATE_ENTITY_TYPE})


@router.post("/{budget_id}/submit-edit")
async def submit_edit_budget(
    budget_id: int,
    payload: BudgetEditRequest,
    user_id: str = Query(...),
    scope_branch: ScopeBranch = None,
):
    """Validasi lalu buat submission otorisasi `budget_update` (PENDING).
    Budget di luar scope cabang → 404; cabang submission = cabang budget."""
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database connection not ready"))
    try:
        result = await service.submit_update(budget_id, payload, user_id, scope_branch)
    except (ValueError, HTTPException) as e:
        return _submit_error(e)
    if result is None:
        return _not_found()
    return ok({**result, "entity_type": service.UPDATE_ENTITY_TYPE})


# ── Delete (maker-checker) ────────────────────────────────────────────────────
# Tidak ada endpoint hapus langsung: hapus anggaran = submission otorisasi `budget_delete`;
# baris dihapus dispatcher `delete_from_payload` setelah disetujui supervisor.


@router.post("/{budget_id}/submit-delete")
async def submit_delete_budget(
    budget_id: int,
    user_id: str = Query(...),
    scope_branch: ScopeBranch = None,
):
    """Buat submission otorisasi `budget_delete` (PENDING).
    Budget di luar scope cabang → 404; cabang submission = cabang budget."""
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database connection not ready"))
    try:
        result = await service.submit_delete(budget_id, user_id, scope_branch)
    except (ValueError, HTTPException) as e:
        return _submit_error(e)
    if result is None:
        return _not_found()
    return ok({**result, "entity_type": service.DELETE_ENTITY_TYPE})


# ── Revise ────────────────────────────────────────────────────────────────────

@router.post("/revise")
async def revise_budget(
    payload: BudgetReviseRequest,
    user_id: str = Query(...),
    scope_branch: ScopeBranch = None,
):
    if not await ping():
        return JSONResponse(
            status_code=503,
            content=err("DB_UNAVAILABLE", "Database connection not ready"),
        )
    # SECURITY: setiap budget_id di body wajib ada & dalam scope cabang (single-branch).
    # Satu saja di luar scope → 404 untuk seluruh batch (tidak ada revisi yang ditulis).
    if not await service.budgets_in_scope(
        [i.budget_id for i in payload.items], scope_branch
    ):
        return _not_found()
    try:
        result = await service.revise_budget(payload, user_id)
    except service.BudgetOnHoldError as e:
        # Budget dengan edit/hapus menunggu otorisasi → seluruh batch ditolak.
        return _submit_error(e)
    return ok(result)


# ── Import (Excel → preview → submission otorisasi `budget_import`) ──────────
# Tidak ada endpoint tulis langsung: data anggaran baru ditulis oleh dispatcher
# otorisasi (`service.import_from_payload`) setelah disetujui supervisor (maker-checker).

_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/import/template")
async def download_import_template():
    content = await asyncio.to_thread(build_template)
    return Response(
        content=content,
        media_type=_XLSX_MIME,
        headers={"Content-Disposition": 'attachment; filename="template-import-anggaran.xlsx"'},
    )


@router.post("/import/preview")
async def preview_import(
    file: UploadFile = File(...),
    period_id: int = Query(...),
    branch_code: str = Query(...),
):
    """Parse + validasi per baris. Tidak menulis apa pun."""
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database connection not ready"))
    data = await file.read()
    try:
        result = await service.preview_import(file.filename or "upload.xlsx", data, period_id, branch_code)
    except ValueError as e:
        return JSONResponse(status_code=422, content=err("VALIDATION_ERROR", safe_error(e)))
    return ok(result)


@router.post("/import/submit")
async def submit_import(
    payload: BudgetImportRequest,
    branch_code: str = Query(...),
    user_id: str = Query(...),
):
    """Validasi ulang lalu buat submission otorisasi `budget_import` (all-or-nothing)."""
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database connection not ready"))
    try:
        result = await service.submit_import(payload, branch_code, user_id)
    except service.ImportValidationError as e:
        return JSONResponse(
            status_code=422, content=err("VALIDATION_ERROR", safe_error(e), details=e.errors)
        )
    except ValueError as e:
        return JSONResponse(status_code=422, content=err("VALIDATION_ERROR", safe_error(e)))
    except HTTPException as e:
        return JSONResponse(status_code=e.status_code, content=err("ERROR", str(e.detail)))
    return ok({**result, "entity_type": service.IMPORT_ENTITY_TYPE})


# ── Transactions ───────────────────────────────────────────────────────────────

@router.get("/{budget_id}/transactions")
async def get_budget_transactions(
    budget_id: int,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=100),
    begin_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    scope_branch: ScopeBranch = None,
):
    if not await ping():
        return JSONResponse(
            status_code=503,
            content=err("DB_UNAVAILABLE", "Database connection not ready"),
        )
    if scope_branch and not await service.budget_in_scope(budget_id, scope_branch):
        return _not_found()
    data = await service.get_budget_transactions(
        budget_id,
        page=page,
        limit=limit,
        begin_date=begin_date,
        end_date=end_date,
    )
    return ok(data.model_dump())


# ── Search ────────────────────────────────────────────────────────────────────

# ── Parameter: BudgetItem master ──────────────────────────────────────────────

@router.get("/parameter/items")
async def list_parameter_items(
    owner_id: int | None = Query(default=None),
    branch_code: str | None = Query(default=None),
):
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database not ready"))
    data = await service.list_master_items(owner_id=owner_id, branch_code=branch_code)
    return ok({"data": [item.model_dump() for item in data]})


@router.post("/parameter/items")
async def create_parameter_item(
    payload: BudgetMasterItemRequest, scope_branch: ScopeBranch = None
):
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database not ready"))
    # SECURITY: induk item (ID di body) milik cabang lain → 404.
    if payload.parent_item_id and not await service.budget_item_in_scope(
        payload.parent_item_id, scope_branch
    ):
        return _not_found("Budget item induk")
    result = await service.create_master_item(payload)
    return ok(result)


@router.put("/parameter/items/{item_id}")
async def update_parameter_item(
    item_id: int, payload: BudgetMasterItemRequest, scope_branch: ScopeBranch = None
):
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database not ready"))
    if scope_branch and not await service.budget_item_in_scope(item_id, scope_branch):
        return _not_found("Budget item")
    if (
        scope_branch
        and payload.parent_item_id
        and not await service.budget_item_in_scope(payload.parent_item_id, scope_branch)
    ):
        return _not_found("Budget item induk")
    try:
        result = await service.update_master_item(item_id, payload)
        return ok(result)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=safe_error(e))


@router.delete("/parameter/items/{item_id}")
async def delete_parameter_item(item_id: int, scope_branch: ScopeBranch = None):
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database not ready"))
    if scope_branch and not await service.budget_item_in_scope(item_id, scope_branch):
        return _not_found("Budget item")
    try:
        await service.delete_master_item(item_id)
        return ok({"item_id": item_id, "deleted": True})
    except ValueError as e:
        raise HTTPException(status_code=409, detail=safe_error(e))


# ── Parameter: BudgetPeriod master ────────────────────────────────────────────

@router.get("/parameter/periods")
async def list_parameter_periods():
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database not ready"))
    data = await service.list_master_periods()
    return ok({"data": [item.model_dump() for item in data]})


@router.post("/parameter/periods")
async def create_parameter_period(year: int = Query(...)):
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database not ready"))
    try:
        result = await service.create_master_period(year)
        return ok(result)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=safe_error(e))


# ── Search ────────────────────────────────────────────────────────────────────

@router.get("/search/codes")
async def search_budget_codes(
    actual_date: str = Query(...),
    branch_code: str = Query(...),
    filter_category: str | None = Query(default=None),
    filter_text: str | None = Query(default=None),
):
    if not await ping():
        return JSONResponse(
            status_code=503,
            content=err("DB_UNAVAILABLE", "Database connection not ready"),
        )
    data = await service.search_budget_codes(
        actual_date,
        branch_code,
        filter_category=filter_category,
        filter_text=filter_text,
    )
    return ok({"data": [item.model_dump() for item in data]})
