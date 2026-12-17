"""Business logic Upload ZIS Non Rutin: daftar bank, default, parse preview, submit (revalidasi
penuh server), list/detail batch 'B', pengajuan hapus dengan guard periode (K2)."""
from __future__ import annotations

import math
import os
from datetime import date
from decimal import Decimal

from app.shared.actor import require_actor

from . import parse, repository as repo
from .schema import (
    ENTITY_DELETE,
    ENTITY_UPLOAD,
    BankDefaults,
    BankOption,
    BatchDetail,
    BatchItemDetail,
    BatchSummary,
    ParseResponse,
    SubmitRequest,
)

# reuse: zis_multi_bank — regex nama donatur
from app.modules.finance.upload.zis_multi_bank.parse import extract_donor_name

HEADER_DESC_MAX = 200  # transaction.batchupload.description VARCHAR(200)
FILENAME_MAX = 400


class RowValidationError(ValueError):
    """Baris/batch tidak lolos validasi server (router → 422 VALIDATION_ERROR)."""


class DeleteConflictError(ValueError):
    """Batch tidak boleh diajukan hapus (router → 409 DELETE_CONFLICT)."""


def _required_branch(branch_code: str | None) -> str:
    branch = (branch_code or '').strip()
    if not branch:
        raise ValueError('Cabang pengguna (branch_code) wajib diisi')
    return branch


def safe_filename(raw: str | None) -> str:
    """Basename saja (tanpa path client), maks 400 karakter."""
    name = os.path.basename((raw or '').replace('\\', '/')).strip()
    return (name or 'upload')[:FILENAME_MAX]


def _format_of(bank: dict) -> parse.BankFormat:
    return parse.get_bank_format(str(bank.get('bank_code') or ''), str(bank.get('bank_name') or ''))


async def _bank_or_404(account_no: str, scope_branch: str | None) -> dict:
    bank = await repo.get_bank_account((account_no or '').strip(), scope_branch)
    if not bank:
        raise LookupError('Rekening bank tidak ditemukan')
    return bank


# ── Bank & default ────────────────────────────────────────────────────────────

async def list_banks(scope_branch: str | None = None) -> list[BankOption]:
    rows = await repo.list_bank_options(scope_branch)
    return [
        BankOption(
            account_no=r['accountno'],
            bank_account_no=r['bank_account_no'],
            account_name=r['account_name'],
            bank_code=r['bank_code'],
            bank_name=r['bank_name'],
            has_default_product=r['productid'] is not None,
            supported=parse.is_supported(r['bank_code']),
            accepted_extensions=parse.accepted_extensions(r['bank_code']),
        )
        for r in rows
    ]


async def get_bank_defaults(account_no: str, branch_code: str, scope_branch: str | None = None) -> BankDefaults:
    bank = await _bank_or_404(account_no, scope_branch)
    branch = _required_branch(branch_code)
    product = await repo.get_default_product(bank, branch)
    donor_id = await repo.get_default_donor_id()
    return BankDefaults(
        account_no=bank['accountno'],
        bank_account_no=bank['bank_account_no'],
        bank_code=bank['bank_code'],
        bank_name=bank['bank_name'],
        supported=parse.is_supported(bank['bank_code']),
        accepted_extensions=parse.accepted_extensions(bank['bank_code']),
        default_product_id=int(product['productid']),
        default_product_name=product['productname'],
        default_donor_id=donor_id,
        default_donor_name=(await repo.get_donor_name(donor_id)) or 'HAMBA ALLAH',
    )


# ── Parse ─────────────────────────────────────────────────────────────────────

async def parse_upload(
    *, account_no: str, filename: str, ext: str, data: bytes,
    branch_code: str, scope_branch: str | None = None,
) -> ParseResponse:
    """Preview: bank dari DB → parser bank; cek periode, duplikat per rekening, donor. Tidak menyimpan."""
    bank = await _bank_or_404(account_no, scope_branch)
    fmt = _format_of(bank)
    parse.ensure_extension(fmt, ext)
    branch = _required_branch(branch_code)
    product = await repo.get_default_product(bank, branch)

    rows = await parse.parse_statement_async(fmt.bank_code, ext, data)

    dated = [r for r in rows if r.error is None and r.transaction_date]
    existing_keys: set = set()
    period_errors: dict[str, str] = {}
    if dated:
        days = sorted({date.fromisoformat(r.transaction_date) for r in dated})
        existing_keys = await repo.get_existing_keys(
            bank['accountno'], bank['bank_account_no'], days[0], days[-1],
        )
        period_errors = await repo.check_dates_open({d.isoformat() for d in days})
    names = {extract_donor_name(parse.clean_description(r.description, product['productname'])) for r in rows}
    donor_map = await repo.find_individual_donors_by_names(names)
    default_donor_id = await repo.get_default_donor_id()

    return parse.build_preview(
        rows,
        filename=safe_filename(filename),
        bank_code=fmt.bank_code,
        bank_name=fmt.bank_name,
        bank_account_no=bank['bank_account_no'],
        product_name=product['productname'],
        existing_keys=existing_keys,
        period_errors=period_errors,
        donor_map=donor_map,
        default_donor_id=default_donor_id,
    )


# ── Submit ────────────────────────────────────────────────────────────────────

def _valid_amount(raw: object) -> Decimal | None:
    """Decimal > 0, finite, maks 2 desimal; selain itu None."""
    if isinstance(raw, bool):
        return None
    try:
        f = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if not math.isfinite(f) or f <= 0:
        return None
    value = Decimal(str(raw))
    if value.as_tuple().exponent < -2:  # type: ignore[operator]
        return None
    return value


def _valid_date(raw: object) -> date | None:
    text = str(raw or '').strip()
    if len(text) != 10:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


async def submit_upload(
    req: SubmitRequest, user_id: str, branch_code: str, scope_branch: str | None = None,
) -> dict:
    """Revalidasi penuh (specs §4; checklist B6/B12) lalu `save_and_submit('zis_non_routine_upload')`.

    `is_valid`/`total_amount`/donor_* dari client tidak dipercaya: nominal, tanggal, periode,
    duplikat, rekening, produk, dan donor dihitung ulang dari DB.
    """
    actor = require_actor(user_id, 'user_id')
    branch = _required_branch(branch_code)
    desc = (req.description or '').strip().upper()
    if not desc:
        raise ValueError('Keterangan wajib diisi')
    if len(desc) > HEADER_DESC_MAX:
        raise ValueError(f'Keterangan maksimal {HEADER_DESC_MAX} karakter')
    if not req.rows:
        raise ValueError('Tidak ada data transaksi yang dapat diproses')
    if len(req.rows) > parse.MAX_DATA_ROWS:
        raise ValueError(f'Jumlah transaksi melebihi batas {parse.MAX_DATA_ROWS} baris per upload')

    bank = await _bank_or_404(req.account_no, scope_branch)
    fmt = _format_of(bank)
    product = await repo.get_default_product(bank, branch)

    cleaned: list[dict] = []
    for r in req.rows:
        prefix = f'Transaksi nomor {r.row_no} tidak valid'
        if not r.is_valid:
            raise RowValidationError(f'{prefix}: {r.process_message or "tidak valid"}')
        amount = _valid_amount(r.amount)
        if amount is None:
            raise RowValidationError(f'{prefix}: Nominal tidak valid')
        tdate = _valid_date(r.transaction_date)
        if tdate is None:
            raise RowValidationError(f'{prefix}: Format tanggal tidak valid')
        cleaned.append({
            'row_no': r.row_no,
            'date': tdate,
            'description': parse.clean_description(r.description, product['productname']),
            'amount': amount,
        })

    days = sorted({c['date'] for c in cleaned})
    period_errors = await repo.check_dates_open({d.isoformat() for d in days})
    for c in cleaned:
        msg = period_errors.get(c['date'].isoformat())
        if msg:
            raise RowValidationError(f'Transaksi nomor {c["row_no"]} tidak valid: {msg}')

    existing = await repo.get_existing_keys(bank['accountno'], bank['bank_account_no'], days[0], days[-1])
    for c in cleaned:
        if parse.dup_key(c['date'].isoformat(), c['description'], c['amount']) in existing:
            raise RowValidationError(f'Transaksi nomor {c["row_no"]} tidak valid: Data sudah pernah di upload')

    for c in cleaned:
        c['donor_name'] = extract_donor_name(c['description'])
    donor_map = await repo.find_individual_donors_by_names({c['donor_name'] for c in cleaned})
    default_donor_id = await repo.get_default_donor_id()

    rows_payload = []
    for c in cleaned:
        matched = donor_map.get(c['donor_name']) if c['donor_name'] else None
        rows_payload.append({
            'row_no': c['row_no'],
            'transaction_date': c['date'].isoformat(),
            'description': c['description'],
            'amount': float(c['amount']),
            'donor_id': matched if matched is not None else default_donor_id,
            'donor_name_from_desc': c['donor_name'],
            'is_donor_registered': 'T' if matched is not None else 'F',
        })
    total = sum((c['amount'] for c in cleaned), Decimal('0'))
    payload = {
        'filename': safe_filename(req.filename),
        'description': desc,
        'account_no': bank['accountno'],
        'bank_account_no': bank['bank_account_no'],
        'bank_code': fmt.bank_code,
        'bank_name': fmt.bank_name,
        'product_id': int(product['productid']),
        'product_name': product['productname'],
        'total_rows': len(rows_payload),
        'total_amount': float(total),
        # m8: scope cabang saat submit ('' = akses semua cabang) — dicek ulang oleh dispatcher
        'scope_branch': (scope_branch or '').strip(),
        'rows': rows_payload,
    }

    from app.modules.finance.monitoring.authorization import service as otorisasi_svc

    return await otorisasi_svc.save_and_submit(
        entity_type=ENTITY_UPLOAD,
        module='keuangan',
        payload=payload,
        user_id=actor,
        branch_code=branch,
    )


# ── List / detail ─────────────────────────────────────────────────────────────

def _summary_fields(r: dict) -> dict:
    return {
        'batch_id': int(r['batchid']),
        'upload_date': r['uploaddate'] or '',
        'upload_user': r['uploaduser'],
        'filename': r['filename'],
        'bank_account_no': r.get('bank_account_no') or '',
        'account_name': r.get('account_name') or '',
        'bank_name': r.get('bank_name') or '',
        'description': r['description'],
        'branch_code': r['branchcode'],
        'total_record': int(r['totalrecord'] or 0),
        'total_amount': float(r['totalamount'] or 0),
        'auth_status': r['authstatus'],
        'authorized_user': r.get('authorizeduser'),
        'is_legacy': not (r['filename'] or '').strip(),
    }


async def list_batches(
    *, page: int = 1, limit: int = 25, begin: str | None = None, end: str | None = None,
    search: str = '', scope_branch: str | None = None,
) -> tuple[list[BatchSummary], int]:
    rows, total = await repo.list_batches(
        page=page, limit=limit, begin=begin, end=end, search=search, scope_branch=scope_branch,
    )
    return [BatchSummary(**_summary_fields(r)) for r in rows], total


async def _delete_blocked_reason(batch_id: int) -> tuple[str | None, list[date]]:
    """Alasan batch tidak boleh dihapus (integritas m7, periode K2), atau None; + daftar tanggal."""
    from .commit import integrity_problem

    problem = integrity_problem(await repo.get_batch_integrity(batch_id))
    if problem:
        return problem, []
    dates = await repo.get_batch_transaction_dates(batch_id)
    errors = await repo.check_dates_open({d.isoformat() for d in dates})
    for d in dates:
        if d.isoformat() in errors:
            return f'Periode akuntansi {d:%Y-%m} sudah ditutup; batch tidak dapat dihapus', dates
    return None, dates


async def get_batch_detail(batch_id: int, scope_branch: str | None = None) -> BatchDetail | None:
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
        items.append(BatchItemDetail(
            batch_item_id=int(it['batchitemid']),
            row_no=idx,
            transaction_date=it['transactiondate'] or '',
            description=it['description'],
            amount=float(it['amount'] or 0),
            transaction_no=it['tx_no'],
            donor_name_from_desc=it['donornamefromdesc'],
            donor_status=donor_status,
        ))

    if (batch['authstatus'] or '') != 'A':
        reason: str | None = 'Batch belum terotorisasi; tidak dapat dihapus'
    else:
        reason, _ = await _delete_blocked_reason(batch_id)
    return BatchDetail(
        **_summary_fields(batch),
        can_delete=reason is None,
        delete_blocked_reason=reason,
        items=items,
    )


# ── Hapus (pengajuan) ─────────────────────────────────────────────────────────

async def submit_delete(
    batch_id: int, user_id: str, branch_code: str, scope_branch: str | None = None,
) -> dict:
    """Pengajuan hapus batch 'B' → otorisasi (selalu PENDING, tanpa kode limit).
    Payload diisi server dari DB; dispatcher hanya mempercayai `batch_id`."""
    actor = require_actor(user_id, 'user_id')
    branch = _required_branch(branch_code)
    batch = await repo.get_batch_by_id(batch_id, scope_branch=scope_branch)
    if not batch:
        raise LookupError(f'Batch {batch_id} tidak ditemukan')
    if await repo.has_pending_delete_submission(batch_id):
        raise DeleteConflictError(
            f'Batch {batch_id} sudah memiliki pengajuan hapus yang sedang menunggu otorisasi'
        )
    if (batch['authstatus'] or '') != 'A':
        raise DeleteConflictError(f'Batch {batch_id} belum terotorisasi; tidak dapat dihapus')
    reason, dates = await _delete_blocked_reason(batch_id)
    if reason:
        raise DeleteConflictError(reason)

    from app.modules.finance.monitoring.authorization import service as otorisasi_svc

    payload = {
        'batch_id': batch_id,
        'filename': batch['filename'],
        'description': batch['description'],
        'account_no': batch['accountno'],
        'total_rows': int(batch['totalrecord'] or 0),
        'total_amount': float(batch['totalamount'] or 0),
        # untuk precheck Tutup Buku (closing/precheck._journal_dates_only)
        'journal_dates': [d.isoformat() for d in dates],
    }
    return await otorisasi_svc.save_and_submit(
        entity_type=ENTITY_DELETE,
        module='keuangan',
        payload=payload,
        user_id=actor,
        branch_code=branch,
    )
