"""Authorization dispatchers, hold guards & pending queries for GA Fixed Assets.

Entities (FROZEN):
  - `ga_asset_depreciation` : Proses Depresiasi Asset (O1=a, maker GA/ADM, checker SPVGA/SPVADM)
  - `ga_asset_mutation`     : Mutasi `init_value` & Penghapusan `status='2'` Aset Tetap (O2=a hybrid)

Both are registered in `_HOLD_GUARD_PROVIDERS` and omitted from `ENTITY_TRANSACTION_CODE`
(zero limit bypass; every submission requires explicit SPVGA/SPVADM approval).
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from fastapi import HTTPException

from app.shared.db import fetch_all, fetch_one, transaction
from app.shared.errors import safe_error

from . import repo, service
from .schema import FixedAssetUpdate

ENTITY_DEPRECIATION = 'ga_asset_depreciation'
ENTITY_MUTATION = 'ga_asset_mutation'
GA_ASSET_ENTITIES = frozenset({ENTITY_DEPRECIATION, ENTITY_MUTATION})

HOLD_STATUSES = ('PENDING', 'PROCESSING')
_META_KEYS = frozenset({'action', 'asset_id', 'before', 'summary', 'preview_rows', 'rows', 'total_amount'})
_PREVIEW_ROW_LIMIT = 200


# ── Canonicalization helpers ──────────────────────────────────────────────────

def canonical_asset_id(payload: dict) -> int:
    raw = (payload or {}).get('asset_id')
    if isinstance(raw, bool):
        raise ValueError('payload.asset_id wajib berupa angka positif')
    try:
        asset_id = int(raw)
    except (TypeError, ValueError):
        raise ValueError('payload.asset_id wajib berupa angka positif') from None
    if asset_id <= 0:
        raise ValueError('payload.asset_id tidak valid')
    payload['asset_id'] = asset_id
    return asset_id


def canonical_depr_key(payload: dict, branch_code: str) -> tuple[str, int]:
    raw_year = (payload or {}).get('year')
    if isinstance(raw_year, bool):
        raise ValueError('payload.year wajib berupa tahun (2000-2100)')
    try:
        year = int(raw_year)
    except (TypeError, ValueError):
        raise ValueError('payload.year wajib berupa angka tahun') from None
    if year < 2000 or year > 2100:
        raise ValueError('payload.year harus berada di rentang 2000-2100')

    branch = (branch_code or (payload or {}).get('branch_code') or '').strip().upper()
    if not branch:
        raise ValueError('branch_code wajib diisi')

    # Strip any client-supplied totals/rows (B12) and write canonical keys
    for key in ('rows', 'total_amount', 'summary', 'preview_rows', 'before'):
        payload.pop(key, None)
    payload['year'] = year
    payload['branch_code'] = branch
    return branch, year


def build_mutation_body(payload: dict, branch_code: str) -> FixedAssetUpdate:
    fields = {k: v for k, v in (payload or {}).items() if k not in _META_KEYS}
    fields['branch_code'] = branch_code
    return FixedAssetUpdate.model_validate(fields)


# ── Hold Guards ───────────────────────────────────────────────────────────────

async def _pending_depreciation(
    conn: Any,
    branch_code: str,
    year: int,
    exclude_submission_id: int | None,
) -> dict | None:
    sql = (
        'SELECT s.id FROM otorisasi.submission s '
        'WHERE s.entity_type = $1 '
        '  AND s.status = ANY(CAST($2 AS TEXT[])) '
        '  AND UPPER(TRIM(s.branch_code)) = $3 '
        "  AND s.payload->>'year' = $4"
    )
    params: list[Any] = [ENTITY_DEPRECIATION, list(HOLD_STATUSES), branch_code, str(year)]
    if exclude_submission_id is not None:
        params.append(int(exclude_submission_id))
        sql += f' AND s.id <> ${len(params)}'
    return await fetch_one(sql + ' LIMIT 1', *params, conn=conn)


async def _pending_mutation(
    conn: Any,
    asset_id: int,
    exclude_submission_id: int | None,
) -> dict | None:
    sql = (
        'SELECT s.id FROM otorisasi.submission s '
        'WHERE s.entity_type = $1 '
        '  AND s.status = ANY(CAST($2 AS TEXT[])) '
        "  AND s.payload->>'asset_id' = $3"
    )
    params: list[Any] = [ENTITY_MUTATION, list(HOLD_STATUSES), str(asset_id)]
    if exclude_submission_id is not None:
        params.append(int(exclude_submission_id))
        sql += f' AND s.id <> ${len(params)}'
    return await fetch_one(sql + ' LIMIT 1', *params, conn=conn)


@asynccontextmanager
async def depreciation_submit_guard(
    payload: dict,
    branch_code: str,
    exclude_submission_id: int | None = None,
) -> AsyncIterator[None]:
    """Validate & recalculate depreciation on server, lock target assets + advisory lock, reject 409 on active hold."""
    try:
        branch, year = canonical_depr_key(payload, branch_code)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(422, safe_error(e)) from e

    async with transaction() as conn:
        await conn.execute(
            "SELECT pg_advisory_xact_lock(hashtext($1))",
            f"ga_depr:{branch}:{year}",
        )
        if await _pending_depreciation(conn, branch, year, exclude_submission_id):
            raise HTTPException(
                409,
                f"Proses depresiasi cabang '{branch}' tahun {year} masih menunggu otorisasi. "
                'Selesaikan (otorisasi/tolak) terlebih dahulu.',
            )
        try:
            calc = await service.calculate_depreciation_schedule(
                branch,
                year,
                conn=conn,
                for_update=True,
                strict=True,
            )
        except Exception as e:  # noqa: BLE001
            raise HTTPException(422, safe_error(e)) from e

        # Stamp server-recalculated summary & compact preview rows onto payload (B12)
        payload['summary'] = calc['summary']
        payload['preview_rows'] = calc['rows'][:_PREVIEW_ROW_LIMIT]
        yield


@asynccontextmanager
async def mutation_submit_guard(
    payload: dict,
    branch_code: str,
    exclude_submission_id: int | None = None,
) -> AsyncIterator[None]:
    """Validate mutation payload, lock asset row `FOR UPDATE`, reject 409 if another mutation is pending."""
    payload.pop('before', None)
    try:
        asset_id = canonical_asset_id(payload)
        body = build_mutation_body(payload, branch_code)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(422, safe_error(e)) from e

    async with transaction() as conn:
        existing = await repo.get_asset_by_id(
            asset_id, scope_branch=branch_code, conn=conn, for_update=True
        )
        if not existing:
            raise HTTPException(
                422, f"Aset tetap {asset_id} tidak ditemukan di cabang submission"
            )
        if not service.requires_authorization_for_update(existing, body):
            raise HTTPException(
                422, 'Mutasi tanpa perubahan nilai perolehan atau penghapusan tidak memerlukan otorisasi'
            )
        if await repo.exists_register_number(body.register_number, exclude_asset_id=asset_id, conn=conn):
            raise HTTPException(422, f"Nomor register '{body.register_number}' sudah digunakan")
        if await _pending_mutation(conn, asset_id, exclude_submission_id):
            raise HTTPException(
                409,
                'Aset tetap ini masih memiliki perubahan/penghapusan yang menunggu otorisasi. '
                'Selesaikan (otorisasi/tolak) terlebih dahulu.',
            )
        payload['action'] = 'retire' if body.status == '2' else 'update'
        yield


# ── Dispatchers (invoked by otorisasi after SPVGA/SPVADM approval) ────────────

async def dispatch_depreciation(payload: dict, user_id: str, branch_code: str) -> int:
    """Recalculate & post depreciation + GL `GT` journal inside a single transaction (B12, O7)."""
    branch, year = canonical_depr_key(dict(payload or {}), branch_code)
    return await service.execute_depreciation_tx(
        branch,
        year,
        maker_user_id=user_id,
        approver_user_id='OTORISASI',
    )


async def dispatch_mutation(payload: dict, user_id: str, branch_code: str) -> int:
    """Apply approved asset value change or retirement inside a transaction."""
    del user_id  # maker recorded via otorisasi submission; update mutates asset state
    work_payload = dict(payload or {})
    asset_id = canonical_asset_id(work_payload)
    body = build_mutation_body(work_payload, branch_code)
    return await service.apply_asset_mutation_tx(asset_id, body, branch_code=branch_code)


# ── Pending submissions helper ────────────────────────────────────────────────

async def list_pending(scope_branch: str | None = None) -> list[dict]:
    params: list[Any] = [list(GA_ASSET_ENTITIES), list(HOLD_STATUSES)]
    sql = (
        'SELECT s.id AS submission_id, s.entity_type, s.status, s.branch_code, '
        "s.payload->>'action' AS action, s.payload->>'asset_id' AS asset_id, "
        "s.payload->>'year' AS year, "
        'CAST(s.submitted_at AS TEXT) AS submitted_at '
        'FROM otorisasi.submission s '
        'WHERE s.entity_type = ANY(CAST($1 AS TEXT[])) '
        '  AND s.status = ANY(CAST($2 AS TEXT[]))'
    )
    if scope_branch:
        params.append(scope_branch)
        sql += f' AND s.branch_code = ${len(params)}'
    rows = await fetch_all(sql + ' ORDER BY s.id DESC LIMIT 500', *params)
    out: list[dict] = []
    for r in rows:
        aid = r.get('asset_id')
        yr = r.get('year')
        out.append({
            'submission_id': r['submission_id'],
            'entity_type': r['entity_type'],
            'status': r['status'],
            'branch_code': r['branch_code'],
            'action': r.get('action') or '',
            'asset_id': int(aid) if aid and str(aid).isdigit() else None,
            'year': int(yr) if yr and str(yr).isdigit() else None,
            'submitted_at': r.get('submitted_at'),
        })
    return out
