"""Refresh ringkasan harian DWH `dwh.agg_collection_daily` (dashboard penghimpunan, Addendum A).

Memanggil fungsi DB `dwh.refresh_agg_collection_daily()` (rebuild penuh dalam satu transaksi) di bawah
`pg_try_advisory_lock` — bila instance lain sedang refresh, putaran ini dilewati. Loop periodik dijalankan
sebagai asyncio task di lifespan (pola sweeper otorisasi). Log hanya jumlah baris + durasi.
"""
from __future__ import annotations

import asyncio
import logging
import os
import time

from app.shared.db import get_pool

logger = logging.getLogger("app.dwh_refresh")

# Kunci advisory unik (modul HR memakai 8_005_000+).
ADVISORY_LOCK_KEY = 8_006_100
DEFAULT_INTERVAL_SECONDS = 600
ENV_INTERVAL = "COLLECTION_DAILY_REFRESH_SECONDS"
# Rebuild penuh bisa melebihi command_timeout pool (15 s) pada data besar.
REFRESH_TIMEOUT_SECONDS = 300


def refresh_interval_seconds() -> int:
    """Interval dari env; 0 = nonaktif; nilai tidak valid/negatif → default."""
    raw = (os.getenv(ENV_INTERVAL) or "").strip()
    if not raw:
        return DEFAULT_INTERVAL_SECONDS
    try:
        value = int(raw)
    except ValueError:
        logger.warning("%s tidak valid, pakai default %ss", ENV_INTERVAL, DEFAULT_INTERVAL_SECONDS)
        return DEFAULT_INTERVAL_SECONDS
    return value if value >= 0 else DEFAULT_INTERVAL_SECONDS


async def refresh_collection_daily() -> int | None:
    """Jalankan refresh sekali. Return jumlah baris, atau None bila dilewati (lock dipegang pihak lain)."""
    async with get_pool().acquire() as conn:
        # Lock level-sesi: harus dibuka pada koneksi yang sama.
        if not await conn.fetchval("SELECT pg_try_advisory_lock($1)", ADVISORY_LOCK_KEY):
            logger.info("collection daily refresh dilewati: lock dipegang proses lain")
            return None
        try:
            started = time.monotonic()
            rows = await conn.fetchval(
                "SELECT dwh.refresh_agg_collection_daily()", timeout=REFRESH_TIMEOUT_SECONDS,
            )
            logger.info(
                "collection daily refresh: rows=%s duration_ms=%d",
                rows, int((time.monotonic() - started) * 1000),
            )
            return int(rows or 0)
        finally:
            await conn.execute("SELECT pg_advisory_unlock($1)", ADVISORY_LOCK_KEY)


async def run_collection_daily_refresh_forever(interval_seconds: int | None = None) -> None:
    """Loop periodik (asyncio task). Interval 0 = nonaktif (langsung selesai). Gagal → log, lanjut."""
    interval = refresh_interval_seconds() if interval_seconds is None else interval_seconds
    if interval <= 0:
        logger.info("collection daily refresh dinonaktifkan (%s=0)", ENV_INTERVAL)
        return
    while True:
        try:
            await refresh_collection_daily()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 — jangan matikan loop; hanya nama tipe (tanpa detail data)
            logger.exception("collection daily refresh gagal: %s", type(exc).__name__)
        await asyncio.sleep(interval)
