"""Async Postgres connection pool helper."""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

import asyncpg


_pool: asyncpg.Pool | None = None
_isf_auth_pool: asyncpg.Pool | None = None


# ── S9: sslmode dari env ─────────────────────────────────────────────────────
# Jangan paksa `sslmode=disable`. `DB_SSLMODE` (default `prefer`: coba TLS, jatuh
# ke non-TLS bila server tidak mendukung — dev lokal tetap jalan). Prod set
# `require`/`verify-full` sesuai lokasi DB. sslmode yang sudah ada di DSN menang.
DEFAULT_SSLMODE = "prefer"
_VALID_SSLMODES = {"disable", "allow", "prefer", "require", "verify-ca", "verify-full"}


def with_sslmode(dsn: str) -> str:
    """Tambahkan `sslmode=<DB_SSLMODE>` ke DSN bila belum ada."""
    query = dsn.split("?", 1)[1] if "?" in dsn else ""
    if any(part.split("=", 1)[0] == "sslmode" for part in query.split("&")):
        return dsn
    mode = (os.getenv("DB_SSLMODE") or DEFAULT_SSLMODE).strip().lower()
    if mode not in _VALID_SSLMODES:
        raise RuntimeError(f"DB_SSLMODE tidak valid: {mode!r}")
    sep = "&" if "?" in dsn else "?"
    return f"{dsn}{sep}sslmode={mode}"


async def init_pool() -> asyncpg.Pool | None:
    """Create pool from DATABASE_URL env. Returns None if unset."""
    global _pool
    dsn = os.getenv("DATABASE_URL", "").strip()
    if not dsn:
        return None
    dsn = with_sslmode(dsn)
    last_exc: Exception | None = None
    for attempt in range(10):
        try:
            _pool = await asyncpg.create_pool(dsn, min_size=0, max_size=10, command_timeout=15)
            return _pool
        except (OSError, asyncpg.PostgresConnectionFailureError) as e:
            last_exc = e
            await asyncio.sleep(2)
    raise RuntimeError(f"Cannot connect to DB after 10 attempts: {last_exc}") from last_exc


async def close_pool() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


def get_pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("Database pool not initialized — set DATABASE_URL and restart")
    return _pool


async def fetch_all(query: str, *args: Any, conn: Any = None) -> list[dict]:
    """`conn` (opsional): pakai koneksi itu (mis. di dalam `transaction()`)."""
    if conn is not None:
        return [dict(r) for r in await conn.fetch(query, *args)]
    async with get_pool().acquire() as conn:
        rows = await conn.fetch(query, *args)
        return [dict(r) for r in rows]


async def fetch_one(query: str, *args: Any, conn: Any = None) -> dict | None:
    """`conn` (opsional): pakai koneksi itu (mis. di dalam `transaction()`)."""
    if conn is not None:
        row = await conn.fetchrow(query, *args)
        return dict(row) if row else None
    async with get_pool().acquire() as conn:
        row = await conn.fetchrow(query, *args)
        return dict(row) if row else None


async def execute(query: str, *args: Any, conn: Any = None) -> None:
    """Execute DML (INSERT/UPDATE/DELETE) without expecting a result row.

    `conn` (opsional): pakai koneksi itu (mis. di dalam `transaction()`).
    """
    if conn is not None:
        await conn.execute(query, *args)
        return
    async with get_pool().acquire() as conn:
        await conn.execute(query, *args)


@asynccontextmanager
async def transaction() -> AsyncIterator[Any]:
    """Satu koneksi + satu transaksi DB untuk tulis multi-statement/multi-tabel.

    ```
    async with transaction() as conn:
        await execute("INSERT ...", a, conn=conn)
        await execute("UPDATE ...", b, conn=conn)
    ```
    Exception di dalam blok → ROLLBACK seluruh statement; keluar normal → COMMIT.
    """
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            yield conn


async def ping() -> bool:
    """Quick health probe — SELECT 1."""
    try:
        async with get_pool().acquire() as conn:
            await conn.fetchval("SELECT 1")
        return True
    except Exception:
        return False


# ── isf_auth pool ────────────────────────────────────────────────────────────
# Auth/RBAC (isf_auth.*) lives in a SEPARATE database (isf_auth_<portal>) since the
# auth-pg migration. Kept as a distinct pool so identity/admin modules can read &
# write isf_auth.* without crossing into the business (enterprise.*) pool.


async def init_isf_auth_pool() -> asyncpg.Pool | None:
    """Create pool from ISF_AUTH_DATABASE_URL env. Returns None if unset."""
    global _isf_auth_pool
    dsn = os.getenv("ISF_AUTH_DATABASE_URL", "").strip()
    if not dsn:
        return None
    dsn = with_sslmode(dsn)
    last_exc: Exception | None = None
    for attempt in range(10):
        try:
            _isf_auth_pool = await asyncpg.create_pool(dsn, min_size=0, max_size=10, command_timeout=15)
            return _isf_auth_pool
        except (OSError, asyncpg.PostgresConnectionFailureError) as e:
            last_exc = e
            await asyncio.sleep(2)
    raise RuntimeError(f"Cannot connect to isf_auth DB after 10 attempts: {last_exc}") from last_exc


async def close_isf_auth_pool() -> None:
    global _isf_auth_pool
    if _isf_auth_pool is not None:
        await _isf_auth_pool.close()
        _isf_auth_pool = None


def get_isf_auth_pool() -> asyncpg.Pool:
    if _isf_auth_pool is None:
        raise RuntimeError(
            "isf_auth pool not initialized — set ISF_AUTH_DATABASE_URL and restart"
        )
    return _isf_auth_pool


async def fetch_all_isf_auth(query: str, *args: Any) -> list[dict]:
    async with get_isf_auth_pool().acquire() as conn:
        rows = await conn.fetch(query, *args)
        return [dict(r) for r in rows]
