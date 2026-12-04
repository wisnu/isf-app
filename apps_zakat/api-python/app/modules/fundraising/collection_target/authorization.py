"""Otorisasi maker-checker Target Penghimpunan (grup FUND-009, legacy FUND011).

Entity `collection_target` (`entity_type` FROZEN setelah rilis). `payload`:
`{action:'edit', period_id, period_year?, items:[{product_id, target_amount}]}`.

Tidak ada tulis langsung ke `fund.colltarget`; BFF memanggil `save-and-submit`, dispatcher di sini
dijalankan setelah SPVADM menyetujui. Target bersifat global (tanpa cabang). Tanpa jurnal,
tanpa limit nominal (tanpa ENTITY_TRANSACTION_CODE → selalu PENDING).

Isi modul:
  - `create_collection_target_from_payload(payload, user_id, branch_code)` — dispatcher idempoten;
  - `collection_target_submit_guard` — 422 payload tidak valid, 409 bila periode sama sudah punya
    submission PENDING/PROCESSING (kunci baris periode `FOR UPDATE`).
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from decimal import Decimal, InvalidOperation
from typing import Any, AsyncIterator

from fastapi import HTTPException

from app.modules.fundraising.collection_target.service import (
    PRODUCT_DETAIL,
    PRODUCT_TYPES,
)
from app.shared.db import fetch_all, fetch_one, transaction
from app.shared.errors import safe_error

ENTITY_COLLECTION_TARGET = 'collection_target'
HOLD_STATUSES = ('PENDING', 'PROCESSING')

# numeric kolom targetamount: batas atas masuk akal (hindari overflow/angka absurd).
_MAX_AMOUNT = Decimal('9999999999999999.99')
_TWO_PLACES = Decimal('0.01')


# ── Parsing & validasi payload (murni, tanpa DB) ──────────────────────────────

def _to_int(value: Any, label: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f'{label} tidak valid')
    try:
        if isinstance(value, float) and not value.is_integer():
            raise ValueError
        n = int(value)
    except (TypeError, ValueError):
        raise ValueError(f'{label} tidak valid') from None
    if n <= 0:
        raise ValueError(f'{label} tidak valid')
    return n


def _to_amount(value: Any, product_id: int) -> Decimal:
    if isinstance(value, bool) or value is None or value == '':
        raise ValueError(f'Target produk {product_id} wajib diisi')
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f'Target produk {product_id} harus berupa angka') from None
    if not amount.is_finite():
        raise ValueError(f'Target produk {product_id} harus berupa angka')
    if amount < 0:
        raise ValueError(f'Target produk {product_id} tidak boleh negatif')
    if amount > _MAX_AMOUNT:
        raise ValueError(f'Target produk {product_id} terlalu besar')
    return amount.quantize(_TWO_PLACES)


def parse_payload(payload: dict) -> tuple[int, list[tuple[int, Decimal]]]:
    """(period_id, [(product_id, amount)]) — ValueError (pesan Indonesia) bila tidak valid."""
    if not isinstance(payload, dict):
        raise ValueError('Payload tidak valid')
    action = str(payload.get('action') or 'edit').lower()
    if action != 'edit':
        raise ValueError("payload.action harus 'edit'")
    period_id = _to_int(payload.get('period_id'), 'period_id')
    raw_items = payload.get('items')
    if not isinstance(raw_items, list) or not raw_items:
        raise ValueError('Daftar target produk tidak boleh kosong')
    seen: set[int] = set()
    items: list[tuple[int, Decimal]] = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            raise ValueError('Item target tidak valid')
        product_id = _to_int(raw.get('product_id'), 'product_id')
        if product_id in seen:
            raise ValueError(f'Produk {product_id} duplikat dalam daftar')
        seen.add(product_id)
        items.append((product_id, _to_amount(raw.get('target_amount'), product_id)))
    return period_id, items


async def _validate_db(
    conn: Any, period_id: int, items: list[tuple[int, Decimal]], *, lock: bool,
) -> None:
    """Periode ada (opsional dikunci) dan semua produk adalah produk C/Z detail."""
    sql = 'SELECT periodid FROM fund.colltargetperiod WHERE periodid = $1'
    if lock:
        sql += ' FOR UPDATE'
    if not await fetch_one(sql, period_id, conn=conn):
        raise ValueError(f'Periode target {period_id} tidak ditemukan')
    ids = [pid for pid, _ in items]
    rows = await fetch_all(
        'SELECT productid FROM transaction.product '
        'WHERE productid = ANY(CAST($1 AS INTEGER[])) '
        'AND producttype = ANY(CAST($2 AS TEXT[])) AND isdetail = $3',
        ids, list(PRODUCT_TYPES), PRODUCT_DETAIL, conn=conn,
    )
    valid = {r['productid'] for r in rows}
    bad = [pid for pid in ids if pid not in valid]
    if bad:
        raise ValueError(
            'Produk bukan produk target penghimpunan (tipe C/Z detail): ' + ', '.join(map(str, bad))
        )


# ── Dispatcher (dipanggil otorisasi setelah approve) ─────────────────────────

async def create_collection_target_from_payload(payload: dict, user_id: str, branch_code: str) -> int:
    """Upsert target per (periode, produk) + `periodamount` = total target periode, satu transaksi.

    Idempoten: menjalankan dua kali dengan payload sama menghasilkan data yang sama.
    Validasi ulang penuh (jangan percaya payload). `user_id`/`branch_code` tidak ditulis —
    `colltarget` tidak punya kolom pelaku; jejak maker ada di `otorisasi.submission`.
    Mengembalikan period_id (result_entity_id).
    """
    period_id, items = parse_payload(payload)
    async with transaction() as conn:
        await _validate_db(conn, period_id, items, lock=True)
        for product_id, amount in items:
            await conn.execute(
                'INSERT INTO fund.colltarget (productid, periodid, targetamount) '
                'VALUES ($1, $2, $3) '
                'ON CONFLICT (periodid, productid) DO UPDATE SET targetamount = EXCLUDED.targetamount',
                product_id, period_id, amount,
            )
        # periodamount = jumlah seluruh target periode (item yang tidak diubah ikut terhitung).
        await conn.execute(
            'UPDATE fund.colltargetperiod SET periodamount = ('
            'SELECT COALESCE(SUM(targetamount), 0) FROM fund.colltarget WHERE periodid = $1'
            ') WHERE periodid = $1',
            period_id,
        )
    return period_id


# ── Submit guard: pre-validasi + hold ─────────────────────────────────────────

async def _pending_for_period(conn: Any, period_id: int, exclude_submission_id: int | None):
    sql = (
        'SELECT s.id FROM otorisasi.submission s '
        'WHERE s.entity_type = $1 AND s.status = ANY(CAST($2 AS TEXT[])) '
        "AND s.payload->>'period_id' = $3"
    )
    params: list = [ENTITY_COLLECTION_TARGET, list(HOLD_STATUSES), str(period_id)]
    if exclude_submission_id is not None:
        params.append(int(exclude_submission_id))
        sql += f' AND s.id <> ${len(params)}'
    return await fetch_one(sql + ' LIMIT 1', *params, conn=conn)


@asynccontextmanager
async def collection_target_submit_guard(
    payload: dict, branch_code: str, exclude_submission_id: int | None = None,
) -> AsyncIterator[None]:
    try:
        period_id, items = parse_payload(payload)
    except ValueError as e:
        raise HTTPException(422, safe_error(e)) from e
    payload['period_id'] = period_id  # kanonik (int) agar hold tidak lolos via '05'/5.0

    # Kunci baris periode selama submission dibuat → dua submit paralel tidak lolos bersamaan.
    async with transaction() as conn:
        try:
            await _validate_db(conn, period_id, items, lock=True)
        except ValueError as e:
            raise HTTPException(422, safe_error(e)) from e
        if await _pending_for_period(conn, period_id, exclude_submission_id):
            raise HTTPException(
                409,
                'Target periode ini masih memiliki perubahan yang menunggu otorisasi. '
                'Selesaikan (otorisasi/tolak) terlebih dahulu.',
            )
        yield
