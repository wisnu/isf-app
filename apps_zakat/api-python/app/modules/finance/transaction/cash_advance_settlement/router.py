"""FastAPI router for Uang Muka Pengembalian (Cash Advance Return, CAR)."""
from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.shared.actor import require_actor
from app.shared.db import get_pool
from app.shared.errors import safe_error
from app.shared.response import err, ok
from app.shared.scope import ScopeBranch
from . import service as cash_advance_settlement_service
from .schema import CashAdvanceSettlementCreate

router = APIRouter(prefix="/transaction/cash-advance-settlement", tags=["cash-advance-settlement"])


@router.get("")
async def list_pengembalian(
    page: int = 1,
    limit: int = 25,
    date_from: str = "",
    date_to: str = "",
    employee_id: str = "",
    branch_code: str = "",
):
    async with get_pool().acquire() as db:
        rows, total = await cash_advance_settlement_service.list_pengembalian(
            db,
            branch_code=branch_code,
            page=page,
            limit=limit,
            date_from=date_from,
            date_to=date_to,
            employee_id=employee_id,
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


@router.post("")
async def create_pengembalian(
    payload: CashAdvanceSettlementCreate,
    user_id: str = Query(default=''),
    branch_code: str = Query(default=''),
):
    from app.modules.finance.monitoring.authorization import service as otorisasi_svc

    # Identitas & cabang diisi BFF dari session (query `user_id`/`branch_code`).
    user_id = require_actor(user_id, 'user_id')
    branch_code = require_actor(branch_code, 'branch_code')

    # Hitung ulang & validasi dari DB SEBELUM submit; payload tersimpan = nilai server
    # (ref_amount/amount/fund_entity dari klien dibuang) → supervisor menyetujui angka sebenarnya.
    try:
        async with get_pool().acquire() as db:
            normalized = await cash_advance_settlement_service.normalize_payload(
                db, payload.model_dump(mode='json'), branch_code, user_id,
            )
    except ValueError as e:
        return JSONResponse(status_code=422, content=err("VALIDATION_ERROR", safe_error(e)))

    result = await otorisasi_svc.save_and_submit(
        entity_type='uang_muka_pengembalian',
        module='keuangan.transaksi.uang-muka-pengembalian',
        payload=normalized,
        user_id=user_id,
        branch_code=branch_code,
    )
    result = dict(result)
    result['preview'] = {
        'ref_amount': normalized['ref_amount'],
        'total_items': normalized['total_amount'],
        'cash_amount': normalized['amount'],
    }
    return ok(result)


def _lookup_error(e: ValueError) -> JSONResponse:
    return JSONResponse(status_code=422, content=err("VALIDATION_ERROR", safe_error(e)))


# Route statis `/lookup/*` WAJIB didaftarkan sebelum `/{transaction_id}`.
@router.get("/lookup/open-cash-advance")
async def lookup_open_cash_advance(employee_id: str, branch_code: str = ""):
    """UM terbuka (belum di-LPJ) karyawan di cabang sesi. `branch_code` wajib."""
    try:
        rows = await cash_advance_settlement_service.lookup_open_cash_advance(
            employee_id=employee_id, branch_code=branch_code,
        )
    except ValueError as e:
        return _lookup_error(e)
    return ok({"rows": rows})


@router.get("/lookup/cash-account")
async def lookup_cash_account(branch_code: str = "", search: str = Query(default="", max_length=100)):
    try:
        rows = await cash_advance_settlement_service.lookup_cash_account(branch_code, search)
    except ValueError as e:
        return _lookup_error(e)
    return ok({"rows": rows})


@router.get("/lookup/fund-product-account")
async def lookup_fund_product_account(cash_account_no: str, branch_code: str = ""):
    try:
        rows = await cash_advance_settlement_service.lookup_fund_product_account(branch_code, cash_account_no)
    except ValueError as e:
        return _lookup_error(e)
    return ok({"rows": rows})


@router.get("/lookup/dist-product")
async def lookup_dist_product(branch_code: str = "", search: str = Query(default="", max_length=100)):
    try:
        rows = await cash_advance_settlement_service.lookup_dist_product(branch_code, search)
    except ValueError as e:
        return _lookup_error(e)
    return ok({"rows": rows})


@router.get("/lookup/gl-account")
async def lookup_gl_account(search: str = Query(default="", max_length=100)):
    rows = await cash_advance_settlement_service.lookup_gl_account(search)
    return ok({"rows": rows})


@router.get("/{transaction_id}/receipt")
async def get_receipt(transaction_id: int, scope_branch: ScopeBranch = None, printed_by: str = ""):
    row = await cash_advance_settlement_service.get_receipt(
        transaction_id, scope_branch=scope_branch, printed_by=printed_by,
    )
    if not row:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", "Kwitansi tidak ditemukan"))
    return ok(row)


@router.get("/{transaction_id}")
async def get_detail(transaction_id: int, scope_branch: ScopeBranch = None):
    row = await cash_advance_settlement_service.get_detail(transaction_id, scope_branch=scope_branch)
    if not row:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", "Data tidak ditemukan"))
    return ok(row)
