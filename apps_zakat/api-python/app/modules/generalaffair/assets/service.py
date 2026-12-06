"""Business logic for GA Fixed Assets, Asset Types & Depreciation."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from app.shared.db import transaction

from . import gl_posting, repo
from .schema import (
    AssetTypeBody,
    COST_K_BY_FUND,
    DEFAULT_GLI_MEMBERS,
    FixedAssetCreate,
    FixedAssetUpdate,
    GLI_DESCRIPTION_BY_CODE,
)


def _as_date(val: Any) -> date | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    return date.fromisoformat(str(val)[:10])


def add_months_day15(d: date, months: int) -> date:
    """Shift `d` by `months` months, clamped to day 15."""
    total_months = (d.year * 12 + (d.month - 1)) + months
    year = total_months // 12
    month = (total_months % 12) + 1
    return date(year, month, 15)


def compute_initial_schedule(
    register_date: date,
    init_value: Decimal,
    depreciation_months: int,
    is_depreciable: str,
) -> tuple[str, Decimal, date | None]:
    """Return `(depr_state, monthly_depreciation_value, next_depr_date)`.

    O4 fix:
    - If `is_depreciable == 'T'` and `depreciation_months <= 0`, raise ValueError.
    - If `register_date.day > 15`, `next_depr_date` = 15th of next month (and `last_depr_date = None`).
    - If `register_date.day <= 15`, `next_depr_date` = 15th of the same month.
    """
    flag = (is_depreciable or 'F').strip().upper()
    if flag != 'T':
        return 'N', Decimal('0.00'), None
    if depreciation_months <= 0:
        raise ValueError('Masa manfaat jenis aset harus > 0 bulan untuk aset yang disusutkan')

    monthly = (init_value / Decimal(depreciation_months)).quantize(
        Decimal('0.01'), rounding=ROUND_HALF_UP
    )
    if register_date.day > 15:
        next_date = add_months_day15(register_date, 1)
    else:
        next_date = date(register_date.year, register_date.month, 15)
    return 'A', monthly, next_date


def compute_depreciation_amount(
    init_value: Decimal,
    depreciation_value: Decimal,
    lifetime_months: int,
    next_sequence: int,
) -> Decimal:
    """Calculate single-period depreciation amount with final-month rounding adjustment."""
    if next_sequence >= lifetime_months and lifetime_months > 0:
        amt = init_value - (Decimal(lifetime_months - 1) * depreciation_value)
        return amt if amt > Decimal('0') else Decimal('0.00')
    return depreciation_value


def resolve_asset_gl_accounts(
    category: str,
    fund_entity: int | None,
    gli_map: dict[str, dict],
) -> tuple[str, str, str, str]:
    """Resolve `(depr_account, depr_name, cost_account, cost_name)` for an asset.

    O6: Rejects missing, empty, or `'NA'` GL account mappings.
    """
    if category == 'T':
        depr_key = 'DEPR_T'
        cost_key = 'COST_T'
    elif category == 'K':
        depr_key = 'DEPR_K'
        cost_key = COST_K_BY_FUND.get(fund_entity or 0, '')
        if not cost_key:
            raise ValueError('Aset kelolaan tidak memiliki jenis dana yang valid (1-4)')
    else:
        raise ValueError(f"Kategori aset tidak valid: '{category}'")

    depr_item = gli_map.get(depr_key) or {}
    cost_item = gli_map.get(cost_key) or {}
    depr_code = (depr_item.get('accountcode') or '').strip()
    cost_code = (cost_item.get('accountcode') or '').strip()

    if not depr_code or depr_code.upper() == 'NA':
        raise ValueError(f"GL Interface '{depr_key}' belum diisi atau bernilai 'NA'")
    if not cost_code or cost_code.upper() == 'NA':
        raise ValueError(f"GL Interface '{cost_key}' belum diisi atau bernilai 'NA'")

    depr_name = (depr_item.get('accountname') or depr_code).strip()
    cost_name = (cost_item.get('accountname') or cost_code).strip()
    return depr_code, depr_name, cost_code, cost_name


# ── Asset Types ───────────────────────────────────────────────────────────────

def _normalize_gli_list(items: list[dict], coa_map: dict[str, str]) -> list[dict]:
    by_code = {i['code']: i for i in items}
    result: list[dict] = []
    for code, default_desc in DEFAULT_GLI_MEMBERS:
        item = by_code.get(code) or {}
        acct_code = (item.get('account_code') or '').strip()
        if acct_code.upper() == 'NA':
            raise ValueError(f"Kode akun untuk '{code}' tidak boleh 'NA'; kosongkan jika belum diisi")
        if acct_code:
            if acct_code not in coa_map:
                raise ValueError(f"Kode akun GL '{acct_code}' ({code}) tidak ditemukan di COA detail aktif")
            acct_name = coa_map[acct_code]
        else:
            acct_name = ''
        result.append({
            'code': code,
            'description': (item.get('description') or default_desc)[:100],
            'account_code': acct_code,
            'account_name': acct_name[:100],
        })
    return result


async def list_asset_type_groups() -> list[dict]:
    return await repo.list_asset_type_groups()


async def list_asset_types(
    *,
    search: str | None = None,
    parent_type_id: int | None = None,
    page: int = 1,
    page_size: int = 25,
) -> dict:
    rows, total = await repo.list_asset_types(
        search=search, parent_type_id=parent_type_id, page=page, page_size=page_size
    )
    return {
        'rows': rows,
        'pagination': {
            'page': page,
            'limit': page_size,
            'total': total,
            'total_pages': -(-total // page_size) if total else 0,
        },
    }


async def lookup_coa(search: str | None = None, limit: int = 50) -> list[dict]:
    return await repo.lookup_coa_detail(search=search, limit=limit)


async def get_asset_type(type_id: int) -> dict | None:
    row = await repo.get_asset_type(type_id)
    if not row:
        return None
    existing_by_code = {m['code']: m for m in row.get('gl_interfaces') or []}
    normalized: list[dict] = []
    for code, default_desc in DEFAULT_GLI_MEMBERS:
        m = existing_by_code.get(code)
        normalized.append({
            'code': code,
            'description': (m.get('description') if m else None) or default_desc,
            'account_code': (m.get('account_code') if m else '') or '',
            'account_name': (m.get('account_name') if m else '') or '',
        })
    row['gl_interfaces'] = normalized
    return row


async def create_asset_type(body: AssetTypeBody) -> dict:
    async with transaction() as conn:
        parent = await repo.get_parent_asset_type(body.parent_type_id, conn=conn)
        if not parent:
            raise ValueError('Grup aset induk tidak ditemukan')
        dup = await repo.get_asset_type_by_name(body.name, conn=conn)
        if dup:
            raise ValueError(f"Jenis aset '{body.name}' sudah terdaftar")

        raw_gli = [g.model_dump() for g in body.gl_interfaces]
        acct_codes = [g['account_code'] for g in raw_gli if g.get('account_code')]
        coa_map = await repo.get_valid_coa_map(acct_codes, conn=conn)
        gli_rows = _normalize_gli_list(raw_gli, coa_map)

        type_id, container_id = await repo.insert_asset_type(
            conn,
            name=body.name,
            code=body.code,
            description=body.description,
            parent_type_id=body.parent_type_id,
            depreciation_months=body.depreciation_months,
            is_depreciable=body.is_depreciable or 'F',
        )
        await repo.upsert_gli_members(conn, container_id, gli_rows)
    return {'asset_type_id': type_id}


async def update_asset_type(type_id: int, body: AssetTypeBody) -> dict | None:
    async with transaction() as conn:
        existing = await repo.get_asset_type(type_id, conn=conn)
        if not existing:
            return None
        parent = await repo.get_parent_asset_type(body.parent_type_id, conn=conn)
        if not parent:
            raise ValueError('Grup aset induk tidak ditemukan')
        dup = await repo.get_asset_type_by_name(body.name, exclude_id=type_id, conn=conn)
        if dup:
            raise ValueError(f"Jenis aset '{body.name}' sudah digunakan jenis aset lain")

        raw_gli = [g.model_dump() for g in body.gl_interfaces]
        acct_codes = [g['account_code'] for g in raw_gli if g.get('account_code')]
        coa_map = await repo.get_valid_coa_map(acct_codes, conn=conn)
        gli_rows = _normalize_gli_list(raw_gli, coa_map)

        container_id = await repo.update_asset_type(
            conn,
            type_id=type_id,
            name=body.name,
            code=body.code,
            description=body.description,
            parent_type_id=body.parent_type_id,
            depreciation_months=body.depreciation_months,
            is_depreciable=body.is_depreciable or 'F',
            container_id=existing.get('gli_container_id'),
        )
        await repo.upsert_gli_members(conn, container_id, gli_rows)
    return {'asset_type_id': type_id}


# ── Fixed Assets ──────────────────────────────────────────────────────────────

async def lookup_asset_types() -> list[dict]:
    return await repo.lookup_asset_types()


async def lookup_branches() -> list[dict]:
    return await repo.lookup_branches()


async def list_assets(
    *,
    search: str | None = None,
    asset_type_id: int | None = None,
    category: str | None = None,
    status: str | None = None,
    branch_code: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> dict:
    rows, total = await repo.list_assets(
        search=search,
        asset_type_id=asset_type_id,
        category=category,
        status=status,
        branch_code=branch_code,
        page=page,
        page_size=page_size,
    )
    return {
        'rows': rows,
        'pagination': {
            'page': page,
            'limit': page_size,
            'total': total,
            'total_pages': -(-total // page_size) if total else 0,
        },
    }


async def get_asset_detail(asset_id: int, *, scope_branch: str | None = None) -> dict | None:
    asset = await repo.get_asset_by_id(asset_id, scope_branch=scope_branch)
    if not asset:
        return None
    asset['depreciation_history'] = await repo.get_asset_depreciation_history(asset_id)
    return asset


async def create_asset(body: FixedAssetCreate, *, actor: str, branch_code: str) -> dict:
    async with transaction() as conn:
        if await repo.exists_register_number(body.register_number, conn=conn):
            raise ValueError(f"Nomor register '{body.register_number}' sudah digunakan")
        asset_type = await repo.get_asset_type(body.asset_type_id, conn=conn)
        if not asset_type:
            raise ValueError('Jenis aset tidak ditemukan')

        depr_state, monthly_val, next_depr_date = compute_initial_schedule(
            body.register_date,
            body.init_value,
            int(asset_type.get('depreciation_months') or 0),
            str(asset_type.get('is_depreciable') or 'F'),
        )
        asset_id = await repo.insert_fixed_asset(
            conn,
            register_number=body.register_number,
            register_date=body.register_date,
            input_user=actor,
            name=body.name,
            branch_code=branch_code,
            depr_state=depr_state,
            asset_type_id=body.asset_type_id,
            book_value=body.init_value,
            init_value=body.init_value,
            depreciation_value=monthly_val,
            model=body.model,
            description=body.description,
            next_depr_date=next_depr_date,
            is_insured=str(body.is_insured),
            insurance_due_date=body.insurance_due_date,
            stnk_due_date=body.stnk_due_date,
            category=body.category,
            fund_entity=body.fund_entity,
        )
    return {'asset_id': asset_id}


def requires_authorization_for_update(existing: dict, body: FixedAssetUpdate) -> bool:
    """O2 hybrid: retiring (`status='2'`) or changing `init_value` requires authorization."""
    if body.status == '2' or existing.get('status') == '2':
        return True
    old_init = Decimal(str(existing.get('init_value') or 0)).quantize(Decimal('0.01'))
    new_init = body.init_value.quantize(Decimal('0.01'))
    return old_init != new_init


async def update_asset_direct(
    asset_id: int,
    body: FixedAssetUpdate,
    *,
    scope_branch: str | None = None,
) -> dict | None:
    """O2 hybrid direct path: update non-financial metadata only."""
    async with transaction() as conn:
        existing = await repo.get_asset_by_id(
            asset_id, scope_branch=scope_branch, conn=conn, for_update=True
        )
        if not existing:
            return None
        if requires_authorization_for_update(existing, body):
            raise ValueError('Perubahan nilai perolehan atau penghapusan aset wajib melalui otorisasi')
        if await repo.exists_register_number(body.register_number, exclude_asset_id=asset_id, conn=conn):
            raise ValueError(f"Nomor register '{body.register_number}' sudah digunakan")
        asset_type = await repo.get_asset_type(body.asset_type_id, conn=conn)
        if not asset_type:
            raise ValueError('Jenis aset tidak ditemukan')

        seq = int(existing.get('depreciation_sequence') or 0)
        init_val = Decimal(str(existing['init_value']))
        book_val = Decimal(str(existing['book_value']))
        depr_val = Decimal(str(existing['depreciation_value']))
        depr_state = str(existing['depreciation_state'])
        last_depr = _as_date(existing.get('last_depr_date'))
        next_depr = _as_date(existing.get('next_depr_date'))

        if seq == 0 and (
            body.asset_type_id != int(existing['asset_type_id'])
            or body.register_date != _as_date(existing.get('register_date'))
        ):
            depr_state, depr_val, next_depr = compute_initial_schedule(
                body.register_date,
                init_val,
                int(asset_type.get('depreciation_months') or 0),
                str(asset_type.get('is_depreciable') or 'F'),
            )
            last_depr = None

        await repo.update_fixed_asset(
            conn,
            asset_id=asset_id,
            register_number=body.register_number,
            register_date=body.register_date,
            name=body.name,
            depr_state=depr_state,
            asset_type_id=body.asset_type_id,
            book_value=book_val,
            init_value=init_val,
            depreciation_value=depr_val,
            model=body.model,
            description=body.description,
            next_depr_date=next_depr,
            last_depr_date=last_depr,
            is_insured=str(body.is_insured),
            insurance_due_date=body.insurance_due_date,
            stnk_due_date=body.stnk_due_date,
            category=body.category,
            fund_entity=body.fund_entity,
            status=str(existing['status']),
            retire_date=_as_date(existing.get('retire_date')),
            retire_reason=existing.get('retire_reason'),
            retire_description=existing.get('retire_description'),
        )
    return {'asset_id': asset_id}


async def apply_asset_mutation_tx(
    asset_id: int,
    body: FixedAssetUpdate,
    *,
    branch_code: str,
) -> int:
    """Dispatcher target for `ga_asset_mutation` inside authorization approval."""
    async with transaction() as conn:
        existing = await repo.get_asset_by_id(
            asset_id, scope_branch=branch_code, conn=conn, for_update=True
        )
        if not existing:
            raise ValueError(f"Aset {asset_id} tidak ditemukan di cabang '{branch_code}'")
        if await repo.exists_register_number(body.register_number, exclude_asset_id=asset_id, conn=conn):
            raise ValueError(f"Nomor register '{body.register_number}' sudah digunakan")
        asset_type = await repo.get_asset_type(body.asset_type_id, conn=conn)
        if not asset_type:
            raise ValueError('Jenis aset tidak ditemukan')

        accum = Decimal(str(existing.get('depreciation_accum_value') or 0))
        seq = int(existing.get('depreciation_sequence') or 0)
        months = int(asset_type.get('depreciation_months') or 0)
        is_depr = str(asset_type.get('is_depreciable') or 'F')

        new_init = body.init_value
        new_book = max(Decimal('0.00'), new_init - accum)

        if body.status == '2':
            depr_state = 'N'
            depr_val = Decimal(str(existing.get('depreciation_value') or 0))
            last_depr = _as_date(existing.get('last_depr_date'))
            next_depr = _as_date(existing.get('next_depr_date'))
        else:
            depr_state, depr_val, calc_next = compute_initial_schedule(
                body.register_date, new_init, months, is_depr
            )
            if seq > 0:
                last_depr = _as_date(existing.get('last_depr_date'))
                next_depr = _as_date(existing.get('next_depr_date'))
                if new_book <= Decimal('0') or (months > 0 and seq >= months):
                    depr_state = 'N'
            else:
                last_depr = None
                next_depr = calc_next

        await repo.update_fixed_asset(
            conn,
            asset_id=asset_id,
            register_number=body.register_number,
            register_date=body.register_date,
            name=body.name,
            depr_state=depr_state,
            asset_type_id=body.asset_type_id,
            book_value=new_book,
            init_value=new_init,
            depreciation_value=depr_val,
            model=body.model,
            description=body.description,
            next_depr_date=next_depr,
            last_depr_date=last_depr,
            is_insured=str(body.is_insured),
            insurance_due_date=body.insurance_due_date,
            stnk_due_date=body.stnk_due_date,
            category=body.category,
            fund_entity=body.fund_entity,
            status=body.status,
            retire_date=body.retire_date,
            retire_reason=body.retire_reason,
            retire_description=body.retire_description,
        )
    return asset_id


# ── Depreciation Schedule & Execution ─────────────────────────────────────────

async def list_accounting_years() -> list[dict]:
    return await repo.list_accounting_years()


async def calculate_depreciation_schedule(
    branch_code: str,
    year: int,
    *,
    today: date | None = None,
    conn: Any = None,
    for_update: bool = False,
    strict: bool = False,
) -> dict:
    """Recalculate all due depreciation rows for `(branch_code, year)` strictly on server (B12)."""
    now_date = today or date.today()
    year_end = date(year, 12, 31)
    cutoff_date = min(year_end, now_date)

    accounting_day = await repo.get_active_accounting_day(conn=conn)
    accounting_year = await repo.get_accounting_year(year, conn=conn)
    assets = await repo.list_depreciable_assets(
        branch_code, cutoff_date, conn=conn, for_update=for_update
    )

    container_ids = [int(a['gli_container_id']) for a in assets if a.get('gli_container_id')]
    gli_by_container = await repo.get_gli_members_by_containers(container_ids, conn=conn)
    existing_periods = await repo.get_existing_depr_periods(
        [int(a['asset_id']) for a in assets], conn=conn
    )

    candidate_rows: list[dict] = []
    issues: list[str] = []
    needed_accounts: set[str] = set()
    asset_ids_with_rows: set[int] = set()

    for asset in assets:
        asset_id = int(asset['asset_id'])
        lifetime = int(asset.get('depreciation_months') or 0)
        is_depr = str(asset.get('is_depreciable') or 'F')
        if is_depr != 'T' or lifetime <= 0:
            continue

        next_depr = _as_date(asset.get('next_depr_date'))
        retire_date = _as_date(asset.get('retire_date'))
        max_asset_date = min(cutoff_date, retire_date) if retire_date else cutoff_date
        if not next_depr or next_depr > max_asset_date:
            continue

        # Validate GL mapping for this asset (O6)
        cid = int(asset.get('gli_container_id') or 0)
        gli_map = gli_by_container.get(cid, {})
        try:
            depr_acct, depr_name, cost_acct, cost_name = resolve_asset_gl_accounts(
                str(asset.get('category') or 'T'),
                asset.get('fund_entity'),
                gli_map,
            )
        except ValueError as e:
            msg = f"Aset {asset['register_number']} ({asset['asset_name']}): {e}"
            if strict:
                raise ValueError(msg) from e
            issues.append(msg)
            continue

        needed_accounts.add(depr_acct)
        needed_accounts.add(cost_acct)

        init_val = Decimal(str(asset['init_value'] or 0))
        depr_val = Decimal(str(asset['depreciation_value'] or 0))
        seq = int(asset.get('depreciation_sequence') or 0)
        accum = Decimal(str(asset.get('depreciation_accum_value') or 0))
        book_val = Decimal(str(asset.get('book_value') or 0))

        cur_date = next_depr
        while cur_date <= max_asset_date and seq < lifetime and book_val > Decimal('0'):
            if (asset_id, cur_date) in existing_periods:
                cur_date = add_months_day15(cur_date, 1)
                continue

            next_seq = seq + 1
            amt = compute_depreciation_amount(init_val, depr_val, lifetime, next_seq)
            if amt <= Decimal('0'):
                break
            if amt > book_val:
                amt = book_val

            # Validate closed period for every transaction date
            period_err = gl_posting.validate_accounting_period(cur_date, accounting_day, accounting_year)
            if period_err:
                if strict:
                    raise ValueError(period_err)
                if period_err not in issues:
                    issues.append(period_err)

            seq = next_seq
            accum += amt
            book_val = max(Decimal('0.00'), book_val - amt)
            asset_ids_with_rows.add(asset_id)

            candidate_rows.append({
                'data_no': len(candidate_rows) + 1,
                'asset_id': asset_id,
                'register_number': asset['register_number'],
                'asset_name': asset['asset_name'],
                'model': asset.get('model') or '',
                'asset_type_name': asset.get('asset_type_name') or '',
                'category': asset.get('category') or 'T',
                'fund_entity': asset.get('fund_entity'),
                'process_date': cur_date.isoformat(),
                'depreciation_sequence': seq,
                'amount': float(amt),
                '_amount_dec': amt,
                '_process_date_obj': cur_date,
                '_new_accum': accum,
                '_new_book': book_val,
                '_lifetime': lifetime,
                '_depr_account': depr_acct,
                '_depr_account_name': depr_name,
                '_depr_cost_account': cost_acct,
                '_depr_cost_name': cost_name,
            })
            cur_date = add_months_day15(cur_date, 1)

    # Validate COA & AccountInstance for all needed accounts (O6 + O7)
    coa_map = await repo.get_valid_coa_map(list(needed_accounts), conn=conn)
    acct_instances = await repo.get_account_instances(branch_code, list(needed_accounts), conn=conn)
    for acct in sorted(needed_accounts):
        if acct not in coa_map:
            msg = f"Akun GL '{acct}' tidak terdaftar pada COA detail aktif (transaction.account)"
            if strict:
                raise ValueError(msg)
            issues.append(msg)
        elif acct not in acct_instances:
            msg = f"AccountInstance untuk akun '{acct}' cabang '{branch_code}' tidak ditemukan"
            if strict:
                raise ValueError(msg)
            issues.append(msg)

    if strict and not candidate_rows:
        raise ValueError(f"Tidak ada aset yang jatuh tempo depresiasi untuk cabang '{branch_code}' tahun {year}")

    total_amount = sum((r['_amount_dec'] for r in candidate_rows), Decimal('0.00'))
    summary = {
        'total_assets': len(asset_ids_with_rows),
        'total_transactions': len(candidate_rows),
        'total_amount': float(total_amount),
    }

    public_rows = [
        {k: v for k, v in r.items() if not k.startswith('_')}
        for r in candidate_rows
    ]
    return {
        'year': year,
        'branch_code': branch_code,
        'summary': summary,
        'rows': public_rows,
        'issues': issues,
        'can_process': bool(candidate_rows) and not issues,
        'accounting_day': (
            _as_date(accounting_day['datevalue']).isoformat()
            if accounting_day and accounting_day.get('datevalue')
            else None
        ),
        '_internal_rows': candidate_rows,
        '_accounting_day': accounting_day,
        '_account_instances': acct_instances,
        '_coa_map': coa_map,
    }


async def execute_depreciation_tx(
    branch_code: str,
    year: int,
    *,
    maker_user_id: str,
    approver_user_id: str,
    today: date | None = None,
) -> int:
    """Execute depreciation + GL `GT` posting atomically in a single `conn.transaction()`."""
    process_date = today or date.today()
    async with transaction() as conn:
        calc = await calculate_depreciation_schedule(
            branch_code,
            year,
            today=process_date,
            conn=conn,
            for_update=True,
            strict=True,
        )
        rows = calc['_internal_rows']
        accounting_day = calc['_accounting_day']
        acct_instances = calc['_account_instances']
        coa_map = calc['_coa_map']

        process_id = await repo.insert_depreciation_log(
            conn, process_date=process_date, user_id=maker_user_id
        )

        # Track per-asset final state after processing its sequence of months
        final_asset_state: dict[int, dict] = {}
        for r in rows:
            asset_id = r['asset_id']
            depr_date: date = r['_process_date_obj']
            amt: Decimal = r['_amount_dec']
            seq: int = r['depreciation_sequence']
            lifetime: int = r['_lifetime']
            new_accum: Decimal = r['_new_accum']
            new_book: Decimal = r['_new_book']
            depr_acct: str = r['_depr_account']
            cost_acct: str = r['_depr_cost_account']
            depr_name = coa_map.get(depr_acct) or r['_depr_account_name']
            cost_name = coa_map.get(cost_acct) or r['_depr_cost_name']

            desc = f"Penyusutan {r['asset_name']} ({r['register_number']}) ke-{seq}"
            personalia_tx_id, personalia_tx_no = await repo.insert_personalia_depr_tx(
                conn,
                process_id=process_id,
                asset_id=asset_id,
                branch_code=branch_code,
                depr_date=depr_date,
                depr_sequence=seq,
                amount=amt,
                description=desc,
                depr_cost_account=cost_acct,
                depr_account=depr_acct,
                maker_user_id=maker_user_id,
                approver_user_id=approver_user_id,
            )

            core_tx_id, _ = await gl_posting.post_depreciation_gl(
                conn,
                branch_code=branch_code,
                tx_date=depr_date,
                process_date=process_date,
                amount=amt,
                description=desc,
                reference_no=personalia_tx_no,
                depr_cost_account=cost_acct,
                depr_cost_name=cost_name,
                depr_account=depr_acct,
                depr_account_name=depr_name,
                maker_user_id=maker_user_id,
                approver_user_id=approver_user_id,
                accounting_day=accounting_day,
                account_instances=acct_instances,
            )
            await repo.set_personalia_core_tx_id(conn, personalia_tx_id, core_tx_id)

            new_state = 'N' if (seq >= lifetime or new_book <= Decimal('0')) else 'A'
            final_asset_state[asset_id] = {
                'new_sequence': seq,
                'new_accum': new_accum,
                'new_book_value': new_book,
                'new_state': new_state,
                'last_depr_date': depr_date,
                'next_depr_date': add_months_day15(depr_date, 1),
            }

        for asset_id, st in final_asset_state.items():
            await repo.update_asset_after_depreciation(conn, asset_id=asset_id, **st)

    return process_id


async def list_depreciation_logs(
    *,
    branch_code: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> dict:
    rows, total = await repo.list_depreciation_logs(
        branch_code=branch_code, page=page, page_size=page_size
    )
    return {
        'rows': rows,
        'pagination': {
            'page': page,
            'limit': page_size,
            'total': total,
            'total_pages': -(-total // page_size) if total else 0,
        },
    }
