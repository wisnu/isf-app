"""Fixture DB untuk test otorisasi yang butuh PostgreSQL live.

Opt-in: set `OTORISASI_TEST_DATABASE_URL` (DSN business DB dengan schema `otorisasi`
+ migrasi 006). Tanpa variabel itu — atau bila DB tidak bisa dihubungi — test yang
memakai fixture `db_pool` otomatis di-skip. Test murni (mock) tetap berjalan.

Data test ditandai `submitted_by LIKE 'PYTEST\\_%'` dan batch `batchid < 0`;
hanya baris itu yang dibersihkan (JANGAN pernah menghapus seluruh tabel).
"""
from __future__ import annotations

import os

import pytest
import pytest_asyncio

from app.shared import db as _db

TEST_USER_PREFIX = 'PYTEST_'
_ENV = 'OTORISASI_TEST_DATABASE_URL'


async def _cleanup(pool) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            r"DELETE FROM otorisasi.submission WHERE submitted_by LIKE 'PYTEST\_%'"
        )
        await conn.execute("DELETE FROM otorisasi.batch_processing WHERE batchid < 0")
        await conn.execute("DELETE FROM transaction.batchupload WHERE batchid < 0")


@pytest_asyncio.fixture
async def db_pool():
    """Pool baru per test (pytest-asyncio: satu event loop per test)."""
    dsn = os.getenv(_ENV, '').strip()
    if not dsn:
        pytest.skip(f'{_ENV} tidak diset — test DB otorisasi di-skip')
    import asyncpg
    try:
        probe = await asyncpg.connect(dsn, timeout=3)
        await probe.close()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f'DB test otorisasi tidak tersedia: {type(exc).__name__}')

    old = os.environ.get('DATABASE_URL')
    os.environ['DATABASE_URL'] = dsn
    try:
        pool = await _db.init_pool()
    finally:
        if old is None:
            os.environ.pop('DATABASE_URL', None)
        else:
            os.environ['DATABASE_URL'] = old
    await _cleanup(pool)
    try:
        yield pool
    finally:
        await _cleanup(pool)
        await _db.close_pool()
