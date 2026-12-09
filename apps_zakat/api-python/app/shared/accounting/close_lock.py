"""Kunci advisory bersama Tutup Buku ↔ posting (kontrak P1, plan.md §Kontrak antarmuka).

K = hashtext('isf:accounting_close'):
- exclusive (`acquire_close_lock`) di setiap chunk Tutup Buku & BackDate;
- shared (`acquire_posting_lock`) di setiap transaksi posting / ubah kalender.
Keduanya `pg_advisory_xact_lock*` → lepas otomatis saat COMMIT/ROLLBACK.
"""

from __future__ import annotations

CLOSE_LOCK_NAME = 'isf:accounting_close'


async def acquire_close_lock(conn) -> None:
    await conn.execute('SELECT pg_advisory_xact_lock(hashtext($1))', CLOSE_LOCK_NAME)


async def acquire_posting_lock(conn) -> None:
    await conn.execute('SELECT pg_advisory_xact_lock_shared(hashtext($1))', CLOSE_LOCK_NAME)
