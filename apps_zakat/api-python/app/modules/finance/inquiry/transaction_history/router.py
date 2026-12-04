from __future__ import annotations
from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from app.modules.finance.inquiry.transaction_history import service
from app.modules.finance.inquiry.transaction_history.delete import delete_transaction
from app.modules.finance.inquiry.transaction_history.export import build_histori_xlsx
from app.shared.db import ping
from app.shared.response import err, ok
from app.shared.errors import safe_error
from app.shared.scope import ScopeBranch

router = APIRouter(prefix='/finance/inquiry/transaction-history', tags=['transaction-history'])
_XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


# S7: `user_id`/`is_spv` hanya diisi BFF dari session (lihat bff-api
# `modules/finance/inquiry.py::is_finance_spv`); endpoint ini hanya bisa dipanggil
# dengan X-Internal-Token. `user_id` wajib non-kosong agar filter inputer non-SPV
# tidak bisa dilewati dengan user_id kosong.
class DeleteRequest(BaseModel):
    user_id: str = Field(min_length=1)
    branch_code: str
    is_spv: bool = False


class RepostRequest(BaseModel):
    user_id: str = Field(min_length=1)
    branch_code: str
    is_spv: bool = False


@router.get('/search')
async def search(
    begin: str = Query(...),
    end: str = Query(...),
    date_type: str = Query(default='actual'),
    sort_by: str = Query(default='actual_date'),
    search_category: str = Query(default='none'),
    search_text: str | None = Query(default=None),
    cash_account_no: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    branch: str | None = Query(default=None),
    is_spv: bool = Query(default=False, description='Diisi BFF dari session (role SPV)'),
    user_id: str = Query(..., min_length=1, description='Diisi BFF dari session'),
):
    if not await ping():
        return JSONResponse(status_code=503, content=err('DB_UNAVAILABLE', 'Database not ready'))
    result = await service.search(
        begin=begin, end=end, date_type=date_type, sort_by=sort_by,
        search_category=search_category, search_text=search_text,
        cash_account_no=cash_account_no, page=page, page_size=page_size,
        branch=branch, is_spv=is_spv, user_id=user_id,
    )
    return ok(result.model_dump())


@router.get('/search/export.xlsx')
async def search_export(
    begin: str = Query(...),
    end: str = Query(...),
    date_type: str = Query(default='actual'),
    sort_by: str = Query(default='actual_date'),
    search_category: str = Query(default='none'),
    search_text: str | None = Query(default=None),
    cash_account_no: str | None = Query(default=None),
    branch: str | None = Query(default=None),
    is_spv: bool = Query(default=False, description='Diisi BFF dari session (role SPV)'),
    user_id: str = Query(..., min_length=1, description='Diisi BFF dari session'),
):
    if not await ping():
        return JSONResponse(status_code=503, content=err('DB_UNAVAILABLE', 'Database not ready'))
    rows = await service.search(
        begin=begin, end=end, date_type=date_type, sort_by=sort_by,
        search_category=search_category, search_text=search_text,
        cash_account_no=cash_account_no, limit=500,
        branch=branch, is_spv=is_spv, user_id=user_id,
    )
    xlsx = build_histori_xlsx(rows, begin, end)
    fname = f'histori-transaksi-{begin}-{end}.xlsx'
    return Response(
        content=xlsx,
        media_type=_XLSX_MIME,
        headers={'Content-Disposition': f'attachment; filename="{fname}"'},
    )


@router.get('/transactions/{transaction_id}')
async def get_detail(transaction_id: int, scope_branch: ScopeBranch = None):
    if not await ping():
        return JSONResponse(status_code=503, content=err('DB_UNAVAILABLE', 'Database not ready'))
    result = await service.detail(transaction_id, scope_branch=scope_branch)
    if not result:
        return JSONResponse(
            status_code=404,
            content=err('NOT_FOUND', f'Transaksi {transaction_id} tidak ditemukan'),
        )
    return ok(result.model_dump())


@router.post('/transactions/{transaction_id}/delete')
async def do_delete(transaction_id: int, req: DeleteRequest, scope_branch: ScopeBranch = None):
    try:
        result = await delete_transaction(
            transaction_id, req.user_id, req.branch_code, req.is_spv,
            scope_branch=scope_branch,
        )
    except LookupError as exc:
        return JSONResponse(status_code=404, content=err('NOT_FOUND', safe_error(exc)))
    except PermissionError as exc:
        if str(exc) == 'INPUTER_FORBIDDEN':
            return JSONResponse(
                status_code=403,
                content=err('FORBIDDEN', 'Anda hanya dapat menghapus transaksi yang Anda input sendiri'),
            )
        return JSONResponse(
            status_code=403,
            content=err('BRANCH_DENIED', 'Anda tidak dapat menghapus transaksi milik cabang lain'),
        )
    except ValueError as exc:
        code = str(exc)
        if code == 'EXTERNAL_TX':
            return JSONResponse(
                status_code=400,
                content=err('EXTERNAL_TX', 'Transaksi dari sistem eksternal tidak dapat dihapus'),
            )
        if code == 'ALREADY_PENDING_DELETE':
            return JSONResponse(
                status_code=409,
                content=err('ALREADY_PENDING_DELETE', 'Transaksi sudah dalam antrean hapus'),
            )
        return JSONResponse(status_code=400, content=err('DELETE_ERROR', safe_error(exc)))
    except Exception as exc:
        return JSONResponse(status_code=500, content=err('SERVER_ERROR', safe_error(exc)))
    return ok(result.model_dump())


@router.post('/transactions/{transaction_id}/repost')
async def do_repost(transaction_id: int, req: RepostRequest, scope_branch: ScopeBranch = None):
    try:
        result = await service.repost_journal(
            transaction_id, req.user_id, req.branch_code, req.is_spv,
            scope_branch=scope_branch,
        )
    except LookupError as exc:
        return JSONResponse(status_code=404, content=err('NOT_FOUND', safe_error(exc)))
    except PermissionError:
        return JSONResponse(
            status_code=403,
            content=err('BRANCH_DENIED', 'Anda tidak dapat memproses transaksi milik cabang lain'),
        )
    except ValueError as exc:
        if 'ALREADY_POSTED' in str(exc):
            return JSONResponse(
                status_code=409,
                content=err('ALREADY_POSTED', 'Transaksi sudah di-posting'),
            )
        return JSONResponse(status_code=400, content=err('REPOST_ERROR', safe_error(exc)))
    except Exception as exc:
        return JSONResponse(status_code=500, content=err('SERVER_ERROR', safe_error(exc)))
    return ok(result.model_dump())
