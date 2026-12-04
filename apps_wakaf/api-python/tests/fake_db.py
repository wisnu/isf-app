"""Fake pool/koneksi asyncpg untuk test tanpa DB (dipakai test budget_owner & otorisasi)."""
from __future__ import annotations

from contextlib import asynccontextmanager


class FakeConn:
    """`handler(kind, sql, args)` mengembalikan hasil; bila hasilnya Exception → di-raise."""

    def __init__(self, handler, log):
        self.handler, self.log, self.outcome = handler, log, None

    @asynccontextmanager
    async def transaction(self):
        try:
            yield
        except BaseException:
            self.outcome = "rollback"
            raise
        self.outcome = "commit"

    def _run(self, kind, sql, args):
        self.log.append((sql, args))
        r = self.handler(kind, sql, args)
        if isinstance(r, Exception):
            raise r
        return r

    async def fetchrow(self, sql, *a):
        return self._run("fetchrow", sql, a)

    async def fetchval(self, sql, *a):
        return self._run("fetchval", sql, a)

    async def fetch(self, sql, *a):
        return self._run("fetch", sql, a) or []

    async def execute(self, sql, *a):
        self._run("execute", sql, a)
        return "OK"


class FakeDB:
    def __init__(self):
        self.log: list = []
        self.conns: list[FakeConn] = []
        self.handler = lambda kind, sql, args: None

    def sqls(self) -> list[str]:
        return [s for s, _ in self.log]


def install_fake_pool(monkeypatch) -> FakeDB:
    d = FakeDB()

    class Pool:
        @asynccontextmanager
        async def acquire(self):
            c = FakeConn(lambda k, s, a: d.handler(k, s, a), d.log)
            d.conns.append(c)
            yield c

    import app.shared.db as dbmod
    monkeypatch.setattr(dbmod, "get_pool", lambda: Pool())
    return d
