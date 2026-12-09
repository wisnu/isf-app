"""Advisory lock bersama Tutup Buku vs posting jurnal (kontrak P1 → P2, dibekukan).

- Chunk Tutup Buku / BackDate mengambil kunci **exclusive**.
- Setiap transaksi posting mengambil kunci **shared** (lewat `assert_posting_date_open`).

Keduanya `pg_advisory_xact_lock*` → otomatis lepas saat transaksi commit/rollback, sehingga
wajib dipanggil di dalam `conn.transaction()`.
"""
from __future__ import annotations

from typing import Any

CLOSE_LOCK_NAME = 'isf:accounting_close'


async def acquire_close_lock(conn: Any) -> None:
    """Kunci exclusive (dipakai proses Tutup Buku / BackDate)."""
    await conn.execute('SELECT pg_advisory_xact_lock(hashtext($1))', CLOSE_LOCK_NAME)


async def acquire_posting_lock(conn: Any) -> None:
    """Kunci shared (dipakai setiap transaksi posting jurnal)."""
    await conn.execute('SELECT pg_advisory_xact_lock_shared(hashtext($1))', CLOSE_LOCK_NAME)
