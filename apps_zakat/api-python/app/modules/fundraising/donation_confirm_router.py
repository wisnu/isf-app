from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse

from app.modules.fundraising.donation_confirm_schema import UpdateDonorBody
from app.modules.fundraising.donation_confirm_service import (
    delete_transaction,
    get_detail,
    get_receipt,
    list_transactions,
    post_journal,
    update_donor,
)
from app.shared.actor import MissingIdentityError
from app.shared.db import ping
from app.shared.response import err, ok
from app.shared.errors import safe_error
from app.modules.distribution.scope_guard import (
    TRANSACTION,
    TRANSACTION_ITEM,
    in_scope,
    not_found,
)
from app.shared.scope import ScopeBranch

router = APIRouter(prefix="/fundraising/donation-confirm", tags=["fundraising-donation-confirm"])


# ── List Transactions ─────────────────────────────────────────────────────────

@router.get("")
async def list_donation_transactions(
    begin_date: str = Query(..., description="ISO YYYY-MM-DD"),
    end_date: str = Query(..., description="ISO YYYY-MM-DD"),
    branch_code: str | None = Query(default=None),
    is_all_branch: bool = Query(default=False),
    search_category: int | None = Query(default=None, description="1=donor_no, 2=donor_name"),
    search_text: str | None = Query(default=None),
    amount_from: float | None = Query(default=None),
    amount_to: float | None = Query(default=None),
    description: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=500),
    page: int = Query(default=1, ge=1),
    scope_branch: ScopeBranch = None,
):
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database not ready"))

    try:
        result = await list_transactions(
            begin_date=begin_date,
            end_date=end_date,
            branch_code=branch_code,
            is_all_branch=is_all_branch,
            search_category=search_category,
            search_text=search_text,
            amount_from=amount_from,
            amount_to=amount_to,
            description=description,
            limit=limit,
            page=page,
            scope_branch=scope_branch,
        )
        return ok({
            "rows": [r.model_dump() for r in result.rows],
            "pagination": result.pagination.model_dump(),
        })
    except ValueError as e:
        return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", safe_error(e)))
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


# ── Delete Transaction ────────────────────────────────────────────────────────

@router.delete("/{transaction_id}")
async def delete_donation_transaction(
    transaction_id: int,
    user_branch_code: str | None = Query(default=None),
    user_branch_access: str = Query(default="single"),
    user_roles: str | None = Query(default=None),
    user_id: str | None = Query(default=None),
    scope_branch: ScopeBranch = None,
):
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database not ready"))
    if not await in_scope(TRANSACTION, transaction_id, scope_branch):
        return not_found('Transaksi tidak ditemukan')

    roles = [r.strip() for r in user_roles.split(",")] if user_roles else []

    try:
        await delete_transaction(
            transaction_id=transaction_id,
            user_branch_code=user_branch_code,
            user_branch_access=user_branch_access,
            user_roles=roles,
            scope_branch=scope_branch,
            user_id=user_id,
        )
        return ok({"status": "deleted", "transaction_id": transaction_id})
    except MissingIdentityError as e:
        return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", str(e)))
    except HTTPException as e:
        return JSONResponse(status_code=e.status_code, content=err("HTTP_ERROR", e.detail))
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


# ── Detail ────────────────────────────────────────────────────────────────────

@router.get("/{transaction_id}")
async def get_donation_detail(transaction_id: int, scope_branch: ScopeBranch = None):
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database not ready"))
    if not await in_scope(TRANSACTION, transaction_id, scope_branch):
        return not_found('Transaksi tidak ditemukan')
    try:
        detail = await get_detail(transaction_id, scope_branch=scope_branch)
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))
    if not detail:
        return not_found('Transaksi tidak ditemukan')
    return ok(detail)


# ── Update Donor ──────────────────────────────────────────────────────────────

@router.put("/items/{transaction_item_id}/donor")
async def update_donation_donor(
    transaction_item_id: int,
    body: UpdateDonorBody,
    scope_branch: ScopeBranch = None,
):
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database not ready"))
    if not await in_scope(TRANSACTION_ITEM, transaction_item_id, scope_branch):
        return not_found('Item transaksi tidak ditemukan')

    try:
        result = await update_donor(
            transaction_item_id=transaction_item_id,
            new_donor_id=body.new_donor_id,
            user_id=body.user_id,
            scope_branch=scope_branch,
        )
        return ok(result)
    except MissingIdentityError as e:
        return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", str(e)))
    except HTTPException as e:
        return JSONResponse(status_code=e.status_code, content=err("HTTP_ERROR", e.detail))
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


# ── Post Journal (Placeholder) ────────────────────────────────────────────────

@router.post("/{transaction_id}/post-journal")
async def post_donation_journal(transaction_id: int, scope_branch: ScopeBranch = None):
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database not ready"))
    if not await in_scope(TRANSACTION, transaction_id, scope_branch):
        return not_found('Transaksi tidak ditemukan')

    try:
        await post_journal(transaction_id)
        return ok({"status": "posted", "transaction_id": transaction_id})
    except NotImplementedError as e:
        return JSONResponse(
            status_code=501,
            content=err("NOT_IMPLEMENTED", "Fitur post_journal belum diimplementasi"),
        )
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


# ── Receipt (Kwitansi) ────────────────────────────────────────────────────────

@router.get("/{transaction_id}/receipt")
async def get_donation_receipt(
    transaction_id: int,
    printed_by: str | None = Query(default=None, description="Diisi BFF dari session"),
    scope_branch: ScopeBranch = None,
):
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database not ready"))
    if not await in_scope(TRANSACTION, transaction_id, scope_branch):
        return not_found('Transaksi tidak ditemukan')
    try:
        receipt = await get_receipt(transaction_id, scope_branch=scope_branch, printed_by=printed_by)
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))
    if not receipt:
        return not_found('Transaksi tidak ditemukan')
    return ok(receipt)
