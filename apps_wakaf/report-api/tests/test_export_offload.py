"""S6 — pembuatan workbook xlsx tidak boleh memblokir event loop.

1. Statis: setiap pemanggilan `build_*_xlsx(...)` di router report-api harus lewat
   `asyncio.to_thread(build_..., ...)` (tidak dipanggil langsung di `async def`).
2. Runtime: dua export jurnal harian besar berjalan bersamaan, `/health` tetap
   merespons cepat dan event loop tidak tersendat. Data DB di-mock (tanpa Postgres).
"""
from __future__ import annotations

import ast
import asyncio
import threading
import time
from pathlib import Path

import httpx
import pytest

APP_DIR = Path(__file__).resolve().parents[1] / "app"
ROUTERS = sorted(p for p in APP_DIR.rglob("router.py"))

N_ROWS = 5_000             # cukup untuk membuat build workbook memakan > 0,5 detik
# Ambang relatif terhadap durasi satu build sinkron (= lama event loop akan beku tanpa
# to_thread). Relatif agar stabil di host lambat/sibuk; batas absolut tetap dicetak.
MAX_LOOP_GAP_RATIO = 0.5
MAX_HEALTH_RATIO = 0.5
TIMING_ATTEMPTS = 3        # ulang hanya pengukuran waktu (host sibuk), lihat L-o


def _direct_build_calls(path: Path) -> list[str]:
    """Pemanggilan langsung `build_*_xlsx(...)`. Bentuk yang benar
    `asyncio.to_thread(build_x, ...)` meneruskan fungsi sebagai Name, bukan Call."""
    bad = []
    for node in ast.walk(ast.parse(path.read_text())):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id.startswith("build_") and node.func.id.endswith("_xlsx")):
            bad.append(f"{path.relative_to(APP_DIR)}:{node.lineno} {node.func.id}")
    return bad


def test_routers_exist():
    assert ROUTERS, "router report-api tidak ditemukan"


@pytest.mark.parametrize("path", ROUTERS, ids=lambda p: str(p.relative_to(APP_DIR)))
def test_build_xlsx_only_via_to_thread(path: Path):
    assert _direct_build_calls(path) == []


def test_some_builds_are_offloaded():
    total = sum(path.read_text().count("asyncio.to_thread(build_") for path in ROUTERS)
    assert total > 0


# ---------------------------------------------------------------------------
# Runtime
# ---------------------------------------------------------------------------

def _rows(n: int) -> list[dict]:
    return [
        {
            "transactionno": f"TRX{i:08d}",
            "journal_date": "2026-01-15",
            "debit_ekuiv": i * 1000.5,
            "credit_ekuiv": 0,
            "account_branch_code": "001",
            "account_code": "110101",
            "account_name": "Kas Besar",
            "subaccountcode": "01",
            "subaccountname": "Sub",
            "description": f"Penerimaan donasi nomor {i}",
            "inputer": "TESTER",
        }
        for i in range(n)
    ]


def test_concurrent_exports_do_not_block_health(monkeypatch):
    from app import main
    from app.modules.finance.reports import router as rmod

    rows = _rows(N_ROWS)

    async def fake_count(*a, **kw):
        return len(rows)

    async def fake_rows(*a, **kw):
        return rows

    async def fake_branches(*a, **kw):
        return [{"name": "Pusat"}]

    monkeypatch.setattr(rmod, "journal_daily_count", fake_count)
    monkeypatch.setattr(rmod, "journal_daily_rows", fake_rows)
    monkeypatch.setattr(rmod, "list_branches", fake_branches)
    monkeypatch.setattr(rmod, "CAP", N_ROWS * 10)

    build_threads: list[int] = []
    real_build = rmod.build_journal_daily_xlsx

    def spy_build(*a, **kw):
        build_threads.append(threading.get_ident())
        return real_build(*a, **kw)

    monkeypatch.setattr(rmod, "build_journal_daily_xlsx", spy_build)
    export_path = f"/api{rmod.router.prefix}/journal-daily/export.xlsx"  # main: include_router(prefix="/api")

    async def scenario():
        loop_thread = threading.get_ident()
        transport = httpx.ASGITransport(app=main.app)  # lifespan (DB) tidak dijalankan
        async with httpx.AsyncClient(transport=transport, base_url="http://t", timeout=120) as client:
            gaps: list[float] = []
            health_lat: list[float] = []
            done = asyncio.Event()

            async def ticker():
                last = time.perf_counter()
                while not done.is_set():
                    await asyncio.sleep(0.01)
                    now = time.perf_counter()
                    gaps.append(now - last - 0.01)
                    last = now

            async def health_probe():
                while not done.is_set():
                    t0 = time.perf_counter()
                    r = await client.get("/health")
                    assert r.status_code == 200
                    health_lat.append(time.perf_counter() - t0)
                    await asyncio.sleep(0.05)

            async def exports():
                t0 = time.perf_counter()
                rs = await asyncio.gather(*[
                    client.get(export_path, params={"begin": "2026-01-01", "end": "2026-01-31", "branch": "001"})
                    for _ in range(2)
                ])
                done.set()
                return rs, time.perf_counter() - t0

            tick = asyncio.create_task(ticker())
            probe = asyncio.create_task(health_probe())
            (responses, export_s) = await exports()
            await asyncio.gather(tick, probe)
            return loop_thread, responses, export_s, gaps, health_lat

    # Kebenaran (status, xlsx valid, build di luar thread event loop) wajib di SETIAP
    # percobaan. Hanya rasio waktu yang boleh diulang: di host sibuk (CPU/memori penuh,
    # banyak proses lain) satu pengukuran bisa meleset walau offload benar (L-o).
    failures: list[str] = []
    for attempt in range(1, TIMING_ATTEMPTS + 1):
        build_threads.clear()
        # Baseline: lama satu build sinkron = lama event loop beku bila tanpa to_thread.
        t0 = time.perf_counter()
        real_build(rows, "001 - Pusat", "01-01-2026 s/d 31-01-2026")
        blocking_s = time.perf_counter() - t0
        assert blocking_s > 0.3, "build terlalu cepat untuk mengukur — naikkan N_ROWS"

        loop_thread, responses, export_s, gaps, health_lat = asyncio.run(scenario())

        for r in responses:
            assert r.status_code == 200
            assert r.content[:4] == b"PK\x03\x04"
        assert len(build_threads) == 2
        assert loop_thread not in build_threads, "build workbook berjalan di thread event loop"
        assert len(health_lat) >= 3, "export terlalu cepat untuk mengukur — naikkan N_ROWS"
        summary = (f"percobaan {attempt}: build sinkron 1x{N_ROWS} baris {blocking_s*1000:.0f} ms; "
                   f"export 2x bersamaan {export_s:.2f}s; loop gap max {max(gaps)*1000:.0f} ms; "
                   f"/health max {max(health_lat)*1000:.0f} ms ({len(health_lat)} probe)")
        print("\n" + summary)
        if (max(gaps) < blocking_s * MAX_LOOP_GAP_RATIO
                and max(health_lat) < blocking_s * MAX_HEALTH_RATIO):
            return
        failures.append(summary)
    pytest.fail("event loop tersendat di semua percobaan:\n" + "\n".join(failures))
