from __future__ import annotations

from . import repository as repo
from .parse import parse_excel_bytes_async
from .schema import (
    PRODUCT_COLUMN_MAP,
    BatchDetail,
    BatchItemDetail,
    BatchSummary,
    ParseResponse,
    SubmitRequest,
    validate_row_amounts,
)


class RowValidationError(ValueError):
    """Baris upload tidak lolos validasi server (router → 422 VALIDATION_ERROR)."""


async def parse_upload(filename: str, data: bytes) -> ParseResponse:
    """Parse file Excel multi-bank dan validasi terhadap rekening bank, duplikat, & donor."""
    known_accounts = await repo.get_known_bank_accounts()
    existing_keys = await repo.get_existing_batch_item_keys()
    donor_map = await repo.get_individual_donor_map()
    default_donor_id = await repo.get_default_donor_id()

    return await parse_excel_bytes_async(
        filename,
        data,
        known_accounts=known_accounts,
        existing_keys=existing_keys,
        donor_map=donor_map,
        default_donor_id=default_donor_id,
    )


async def submit_upload(req: SubmitRequest, user_id: str, branch_code: str) -> dict:
    """Validasi ketat dan kirim batch Upload ZIS Multi Bank ke otorisasi.submission."""
    desc = req.description.strip().upper()
    if not desc:
        raise ValueError('Keterangan wajib diisi')
    if not req.rows:
        raise ValueError('Tidak ada data transaksi yang dapat diproses')

    invalid_rows = [r for r in req.rows if not r.is_valid]
    if invalid_rows:
        first = invalid_rows[0]
        raise RowValidationError(
            f'Transaksi nomor {first.row_no} tidak valid: {first.process_message}'
        )

    # H2: jangan percaya amount/is_valid dari client — validasi ulang nominal di server.
    for r in req.rows:
        msg = validate_row_amounts(r.model_dump())
        if msg:
            raise RowValidationError(msg)

    from app.modules.finance.monitoring.authorization import service as otorisasi_svc

    total_amount = sum(r.amount for r in req.rows)
    payload = {
        'filename': req.filename,
        'description': desc,
        'total_rows': len(req.rows),
        'total_amount': total_amount,
        'rows': [r.model_dump() for r in req.rows],
    }
    return await otorisasi_svc.save_and_submit(
        entity_type='zis_multi_bank_upload',
        module='keuangan',
        payload=payload,
        user_id=user_id,
        branch_code=branch_code,
    )


async def list_batches(
    *,
    page: int = 1,
    limit: int = 25,
    begin: str | None = None,
    end: str | None = None,
    search: str = '',
    branch_code: str = '',
) -> tuple[list[BatchSummary], int]:
    """List batch Upload ZIS Multi Bank dengan pagination."""
    rows, total = await repo.list_batches(
        page=page,
        limit=limit,
        begin=begin,
        end=end,
        search=search,
        branch_code=branch_code,
    )
    items = [
        BatchSummary(
            batch_id=int(r['batchid']),
            filename=r['filename'],
            description=r['description'],
            upload_date=r['uploaddate'] or '',
            upload_user=r['uploaduser'],
            branch_code=r['branchcode'],
            total_record=int(r['totalrecord']),
            total_amount=float(r['totalamount']),
            auth_status=r['authstatus'],
            authorized_user=r['authorizeduser'],
        )
        for r in rows
    ]
    return items, total


async def get_batch_detail(batch_id: int, scope_branch: str | None = None) -> BatchDetail | None:
    """Ambil detail batch + item transaksi Upload ZIS Multi Bank."""
    batch = await repo.get_batch_by_id(batch_id, scope_branch=scope_branch)
    if not batch:
        return None

    default_donor_id = await repo.get_default_donor_id()
    raw_items = await repo.get_batch_items(batch_id)

    items: list[BatchItemDetail] = []
    for idx, it in enumerate(raw_items, start=1):
        donor_id = int(it['donorid']) if it['donorid'] is not None else default_donor_id
        if donor_id == default_donor_id:
            donor_status = '0'
        elif it['iscreatenewdonor'] == 'T':
            donor_status = '2'
        else:
            donor_status = '1'

        product_vals = {
            json_field: float(it[db_col] or 0)
            for (_k, json_field, db_col) in PRODUCT_COLUMN_MAP
        }
        items.append(
            BatchItemDetail(
                batch_item_id=int(it['batchitemid']),
                row_no=idx,
                bank_account_no=it['bankaccountno'],
                transaction_date=it['transactiondate'] or '',
                description=it['description'],
                reference_no=it['referenceno'],
                amount=float(it['amount']),
                transaction_no=it['tx_no'],
                donor_name_from_desc=it['donornamefromdesc'],
                donor_status=donor_status,
                **product_vals,
            )
        )

    return BatchDetail(
        batch_id=int(batch['batchid']),
        filename=batch['filename'],
        description=batch['description'],
        upload_date=batch['uploaddate'] or '',
        upload_user=batch['uploaduser'],
        branch_code=batch['branchcode'],
        total_record=int(batch['totalrecord']),
        total_amount=float(batch['totalamount']),
        auth_status=batch['authstatus'],
        authorized_user=batch['authorizeduser'],
        items=items,
    )


async def submit_delete(
    batch_id: int, user_id: str, branch_code: str, scope_branch: str | None = None
) -> dict:
    """Submit permintaan hapus/rollback batch Upload ZIS Multi Bank ke otorisasi."""
    batch = await repo.get_batch_by_id(batch_id, scope_branch=scope_branch)
    if not batch:
        raise LookupError(f'Batch {batch_id} tidak ditemukan')
    if await repo.has_pending_delete_submission(batch_id):
        raise ValueError(f'Batch {batch_id} sudah memiliki pengajuan hapus yang sedang menunggu otorisasi')

    from app.modules.finance.monitoring.authorization import service as otorisasi_svc

    payload = {
        'batch_id': batch_id,
        'filename': batch['filename'],
        'description': batch['description'],
        'total_rows': int(batch['totalrecord'] or 0),
        'total_amount': float(batch['totalamount'] or 0),
    }
    return await otorisasi_svc.save_and_submit(
        entity_type='zis_multi_bank_delete',
        module='keuangan',
        payload=payload,
        user_id=user_id,
        branch_code=branch_code,
    )
