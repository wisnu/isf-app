"""FastAPI router for Piutang (Pinjam/Bayar) endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse

from app.shared.actor import require_actor
from app.shared.db import get_pool
from app.shared.response import err, ok
from app.shared.errors import safe_error
from app.shared.scope import ScopeBranch
from . import service as receivable_service
from .schema import ReceivableCreate, ReceivableUpdate, _ReceivablePayloadBase


router = APIRouter(prefix='/transaction/receivable', tags=['receivable'])


def _scope(scope_branch: str | None, legacy_branch_code: str = '') -> str | None:
    """Scope branch efektif: `scope_branch` (BFF baru) atau `branch_code` (kontrak lama)."""
    return (scope_branch or '').strip() or (legacy_branch_code or '').strip() or None


def _pagination(page: int, limit: int, total: int) -> dict:
    return {
        'page': page,
        'limit': limit,
        'total': total,
        'total_pages': -(-total // limit) if total else 0,
    }


async def _submit_receivable(
    payload: _ReceivablePayloadBase,
    original_transaction_id: int | None = None,
    enforce_branch: str = '',
) -> dict:
    from app.modules.finance.monitoring.authorization import service as otorisasi_svc

    user_id = require_actor(payload.inputer_id, 'inputer_id')
    branch_code = (payload.branch_code or '').strip() or '001'

    async with get_pool().acquire() as db:
        if original_transaction_id is not None:
            # enforce_branch = scope branch: transaksi cabang lain → 404 (tidak bocorkan keberadaan).
            existing = await receivable_service.get_receivable_detail(
                db, original_transaction_id, scope_branch=enforce_branch or None
            )
            if not existing:
                raise HTTPException(status_code=404, detail='Transaksi piutang tidak ditemukan')
            if (existing.get('auth_status') or '') == 'C':
                raise HTTPException(status_code=400, detail='Transaksi piutang sudah dibatalkan')

        try:
            debtor = await receivable_service.get_debtor_by_id(
                db, payload.debtor_id, payload.debtor_type or ''
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=safe_error(exc)) from exc
        if not debtor:
            raise HTTPException(status_code=404, detail=f'Debtor {payload.debtor_id} tidak ditemukan')

        if payload.transaction_type == 'B':
            ar_exists = await receivable_service.has_ar_account(
                db,
                debtor_type=debtor['debtor_type'],
                debtor_id=int(debtor['debtor_id']),
                debtor_code=debtor['debtor_code'],
                branch_code=branch_code,
            )
            if not ar_exists:
                raise HTTPException(
                    status_code=400,
                    detail='Rekening piutang belum dibuat. Buat transaksi Pinjam (EAR) terlebih dahulu.',
                )

    data = payload.model_dump(exclude={'inputer_id', 'branch_code'})
    data['debtor_id'] = int(debtor['debtor_id'])
    data['debtor_code'] = debtor['debtor_code']
    data['debtor_name'] = debtor['debtor_name']
    data['debtor_type'] = debtor['debtor_type']
    data['fund_entity'] = 4
    data['amount'] = float(payload.amount)
    data['items'] = [{'amount': float(payload.amount)}]
    if original_transaction_id is not None:
        data['original_transaction_id'] = original_transaction_id

    try:
        result = await otorisasi_svc.save_and_submit(
            entity_type='piutang',
            module='finance.transactions.receivable',
            payload=data,
            user_id=user_id,
            branch_code=branch_code,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=safe_error(exc)) from exc

    if result.get('transaction_id'):
        async with get_pool().acquire() as db:
            tx_no = await receivable_service.get_transaction_no(db, int(result['transaction_id']))
        if tx_no:
            result['transaction_no'] = tx_no

    return result


# ============================================================================
# LIST & LOOKUPS (static routes BEFORE /{transaction_id})
# ============================================================================


@router.get('')
@router.get('/', include_in_schema=False)
async def list_receivable(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=200),
    transaction_type: str = '',
    debtor_type: str = '',
    date_from: str = '',
    date_to: str = '',
    branch_code: str = '',
):
    """List Piutang transactions (Pinjam/Bayar) with optional filters."""
    async with get_pool().acquire() as db:
        rows, total = await receivable_service.list_receivable(
            db,
            branch_code=branch_code,
            page=page,
            limit=limit,
            transaction_type=transaction_type,
            debtor_type=debtor_type,
            date_from=date_from,
            date_to=date_to,
        )

    return ok({'rows': rows, 'pagination': _pagination(page, limit, total)})


@router.get('/debtors')
@router.get('/debtor/', include_in_schema=False)
@router.get('/debtor/lookup', include_in_schema=False)
async def lookup_debtors(
    q: str = '',
    search: str = '',
    limit: int = Query(default=50, ge=1, le=200),
    branch_code: str = '',
):
    """Lookup debtors by name/code (from DEBTOR_ALL view)."""
    async with get_pool().acquire() as db:
        rows = await receivable_service.lookup_debtors(
            db,
            branch_code=branch_code,
            search=search or q,
            limit=limit,
        )
    return ok({'rows': rows})


@router.get('/external-debtors')
@router.get('/debtor-external/', include_in_schema=False)
async def list_external_debtors(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=200),
    q: str = '',
    search: str = '',
    branch_code: str = '',
):
    """List external debtors with pagination."""
    async with get_pool().acquire() as db:
        rows, total = await receivable_service.list_external_debtors(
            db,
            branch_code=branch_code,
            search=search or q,
            page=page,
            limit=limit,
        )
    return ok({'rows': rows, 'pagination': _pagination(page, limit, total)})


@router.get('/cash-accounts')
async def lookup_cash_accounts(
    search: str = '',
    q: str = '',
    branch_code: str = '',
):
    """Lookup active cash/bank accounts."""
    async with get_pool().acquire() as db:
        rows = await receivable_service.lookup_cash_accounts(
            db,
            branch_code=branch_code,
            search=search or q,
        )
    return ok({'rows': rows})


@router.get('/gl-accounts')
async def lookup_gl_accounts(
    search: str = '',
    q: str = '',
):
    """Lookup detail GL accounts from transaction.account."""
    async with get_pool().acquire() as db:
        rows = await receivable_service.lookup_gl_accounts(
            db,
            search=search or q,
        )
    return ok({'rows': rows})


# ============================================================================
# DETAIL & WRITE via Otorisasi
# ============================================================================


@router.get('/{transaction_id}')
async def get_receivable(
    transaction_id: int,
    scope_branch: ScopeBranch = None,
    branch_code: str = '',
):
    """Get Receivable detail by transaction ID.

    `scope_branch` (atau `branch_code` lama) terisi → transaksi cabang lain = 404.
    """
    scope = _scope(scope_branch, branch_code)
    async with get_pool().acquire() as db:
        row = await receivable_service.get_receivable_detail(db, transaction_id, scope_branch=scope)
    if not row:
        return JSONResponse(status_code=404, content=err('NOT_FOUND', 'Data tidak ditemukan'))
    return ok(row)


@router.post('')
@router.post('/', include_in_schema=False)
async def create_receivable(payload: ReceivableCreate):
    """Create new Receivable (Pinjam/Bayar) via otorisasi save-and-submit."""
    result = await _submit_receivable(payload)
    return ok(result)


@router.put('/{transaction_id}')
async def update_receivable(
    transaction_id: int,
    payload: ReceivableUpdate,
    scope_branch: ScopeBranch = None,
    branch_code: str = '',
):
    """Update Receivable (cancel existing + create replacement via otorisasi).

    `scope_branch` (atau `branch_code` lama) terisi → transaksi cabang lain = 404.
    """
    scope = _scope(scope_branch, branch_code)
    async with get_pool().acquire() as db:
        existing = await receivable_service.get_receivable_detail(db, transaction_id, scope_branch=scope)
    if not existing:
        return JSONResponse(status_code=404, content=err('NOT_FOUND', 'Transaksi piutang tidak ditemukan'))
    result = await _submit_receivable(
        payload,
        original_transaction_id=transaction_id,
        enforce_branch=scope or '',
    )
    return ok(result)
