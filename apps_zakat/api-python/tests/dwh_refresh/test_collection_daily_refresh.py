"""Job refresh ringkasan harian: advisory lock, interval env, ketahanan loop. DB di-mock."""
from __future__ import annotations

import asyncio

import pytest

from app.modules.dwh_refresh import service as svc


class FakeConn:
    def __init__(self, lock_free: bool = True, refresh_exc: Exception | None = None, rows: int = 2176):
        self.lock_free, self.refresh_exc, self.rows = lock_free, refresh_exc, rows
        self.calls: list[tuple[str, tuple]] = []

    async def fetchval(self, q, *a, **kw):
        self.calls.append((q, a))
        if "pg_try_advisory_lock" in q:
            return self.lock_free
        if "refresh_agg_collection_daily" in q:
            assert kw.get("timeout") == svc.REFRESH_TIMEOUT_SECONDS
            if self.refresh_exc:
                raise self.refresh_exc
            return self.rows
        raise AssertionError(q)

    async def execute(self, q, *a):
        self.calls.append((q, a))


class FakePool:
    def __init__(self, conn):
        self.conn = conn

    def acquire(self):
        conn = self.conn

        class _Ctx:
            async def __aenter__(self_):
                return conn

            async def __aexit__(self_, *exc):
                return False

        return _Ctx()


def _patch(monkeypatch, conn):
    monkeypatch.setattr(svc, "get_pool", lambda: FakePool(conn))


def test_refresh_runs_under_lock_and_unlocks(monkeypatch):
    conn = FakeConn()
    _patch(monkeypatch, conn)
    assert asyncio.run(svc.refresh_collection_daily()) == 2176
    sqls = [q for q, _ in conn.calls]
    assert "pg_try_advisory_lock" in sqls[0] and "refresh_agg_collection_daily" in sqls[1]
    assert "pg_advisory_unlock" in sqls[2]
    assert all(a == (svc.ADVISORY_LOCK_KEY,) for q, a in conn.calls if "advisory" in q)


def test_refresh_skipped_when_lock_held(monkeypatch):
    conn = FakeConn(lock_free=False)
    _patch(monkeypatch, conn)
    assert asyncio.run(svc.refresh_collection_daily()) is None
    sqls = [q for q, _ in conn.calls]
    assert not any("refresh_agg_collection_daily" in q for q in sqls)
    assert not any("pg_advisory_unlock" in q for q in sqls)  # lock bukan milik kita


def test_lock_released_even_when_refresh_fails(monkeypatch):
    conn = FakeConn(refresh_exc=RuntimeError("boom"))
    _patch(monkeypatch, conn)
    with pytest.raises(RuntimeError):
        asyncio.run(svc.refresh_collection_daily())
    assert any("pg_advisory_unlock" in q for q, _ in conn.calls)


@pytest.mark.parametrize("raw,expected", [
    (None, 600), ("", 600), ("0", 0), ("30", 30), ("abc", 600), ("-5", 600),
])
def test_interval_from_env(monkeypatch, raw, expected):
    if raw is None:
        monkeypatch.delenv(svc.ENV_INTERVAL, raising=False)
    else:
        monkeypatch.setenv(svc.ENV_INTERVAL, raw)
    assert svc.refresh_interval_seconds() == expected


def test_interval_zero_disables_loop(monkeypatch):
    async def boom():
        raise AssertionError("tidak boleh refresh saat nonaktif")
    monkeypatch.setattr(svc, "refresh_collection_daily", boom)
    asyncio.run(asyncio.wait_for(svc.run_collection_daily_refresh_forever(0), timeout=1))


def test_loop_survives_exception_and_continues(monkeypatch):
    state = {"n": 0}

    async def flaky():
        state["n"] += 1
        if state["n"] == 1:
            raise RuntimeError("db down")
        return 1

    async def fast_sleep(_):
        if state["n"] >= 3:
            raise asyncio.CancelledError

    monkeypatch.setattr(svc, "refresh_collection_daily", flaky)
    monkeypatch.setattr(svc.asyncio, "sleep", fast_sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(svc.run_collection_daily_refresh_forever(5))
    assert state["n"] == 3  # lanjut setelah exception pertama


def test_no_double_colon_cast_in_sql():
    import inspect
    assert "::" not in inspect.getsource(svc)
