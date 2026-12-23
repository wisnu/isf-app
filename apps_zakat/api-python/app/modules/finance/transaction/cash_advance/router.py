"""FastAPI router for Uang Muka Penyerahan (Cash Advance) endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Query
from fastapi.responses import JSONResponse

from app.shared.db import get_pool
from app.shared.actor import require_actor
from app.shared.response import err, ok
from app.shared.scope import ScopeBranch
from . import service as cash_advance_service
from .schema import (
    CashAdvanceCreate,
    CashAdvanceUpdate,
)


router = APIRouter(prefix="/transaction/cash-advance", tags=["cash-advance"])


# ============================================================================
# LIST & DETAIL
# ============================================================================


@router.get("")
async def list_uang_muka(
    page: int = 1,
    limit: int = 25,
    date_from: str = "",
    date_to: str = "",
    employee_id: str = "",
    authstatus: str = "",
    branch_code: str = "",
):
    """List Uang Muka transactions."""
    async with get_pool().acquire() as db:
        rows, total = await cash_advance_service.list_uang_muka(
            db,
            branch_code=branch_code,
            page=page,
            limit=limit,
            date_from=date_from,
            date_to=date_to,
            employee_id=employee_id,
            authstatus=authstatus,
        )

    return ok({
        "rows": rows,
        "pagination": {
            "page": page,
            "limit": limit,
            "total": total,
            "total_pages": -(-total // limit) if total else 0,
        },
    })


@router.get("/lookup/employee")
async def lookup_employee(
    search: str = "",
    branch_code: str = "",
    active_only: bool = True,
):
    """Lookup karyawan (personalia). `active_only=false` untuk LPJ: pemegang UM yang sudah nonaktif tetap bisa di-LPJ."""
    rows = await cash_advance_service.lookup_employee(
        search=search, branch_code=branch_code, active_only=active_only,
    )
    return ok({"rows": rows})


@router.get("/lookup/cash-account")
async def lookup_cash_account(
    branch_code: str = "",
):
    """Lookup cash account."""
    rows = await cash_advance_service.lookup_cash_account(branch_code=branch_code)
    return ok({"rows": rows})


@router.get("/lookup/budget")
async def lookup_budget(
    search: str = "",
):
    """Lookup budget."""
    rows = await cash_advance_service.lookup_budget(search=search)
    return ok({"rows": rows})


@router.get("/{transaction_id}")
async def get_uang_muka(
    transaction_id: int,
    scope_branch: ScopeBranch = None,
):
    """Get Uang Muka detail by ID (scope_branch → cabang lain = 404)."""
    async with get_pool().acquire() as db:
        row = await cash_advance_service.get_uang_muka_detail(
            db, transaction_id, scope_branch=scope_branch
        )
    if not row:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", "Data tidak ditemukan"))
    return ok(row)


# ============================================================================
# CREATE / UPDATE / DELETE via Otorisasi
# ============================================================================


@router.post("")
async def create_uang_muka(
    payload: CashAdvanceCreate,
    user_id: str = Query(default=''),
    branch_code: str = Query(default=''),
):
    """Create new Uang Muka via otorisasi save-and-submit."""
    from app.modules.finance.monitoring.authorization import service as otorisasi_svc

    # Identitas & cabang diisi BFF dari session (query `user_id`/`branch_code`);
    # dulu dibaca dari `request.state.session` yang tidak pernah ada → 500.
    user_id = require_actor(user_id, 'user_id')
    branch_code = require_actor(branch_code, 'branch_code')

    result = await otorisasi_svc.save_and_submit(
        entity_type='uang_muka',
        module='keuangan.transaksi.uang-muka-penyerahan',
        payload=payload.model_dump(),
        user_id=user_id,
        branch_code=branch_code,
    )

    return ok(result)


@router.put("/{transaction_id}")
async def update_uang_muka(
    transaction_id: int,
    payload: CashAdvanceUpdate,
    request: Request,
):
    raise HTTPException(status_code=501, detail="Not yet implemented")


@router.delete("/{transaction_id}")
async def delete_uang_muka(
    transaction_id: int,
    request: Request,
):
    raise HTTPException(status_code=501, detail="Not yet implemented")
