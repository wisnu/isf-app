"""Fake asyncpg conn/pool bersama untuk test fundraising (tanpa DB)."""

from __future__ import annotations

from contextlib import asynccontextmanager


class FakeConn:
    """`fetchrow` mengembalikan antrian `rows` berurutan; `execute` mencatat SQL & status."""

    def __init__(self, rows=(), fetchval=None, exec_status="UPDATE 1"):
        self.rows = list(rows)
        self._fetchval = fetchval
        self.exec_status = exec_status
        self.sql: list[str] = []
        self.args: list[tuple] = []
        self.entered_tx = False

    @asynccontextmanager
    async def transaction(self):
        self.entered_tx = True
        yield self

    async def fetchrow(self, sql, *args):
        self.sql.append(sql)
        self.args.append(args)
        return self.rows.pop(0) if self.rows else None

    async def fetch(self, sql, *args):
        self.sql.append(sql)
        return []

    async def fetchval(self, sql, *args):
        self.sql.append(sql)
        self.args.append(args)
        v = self._fetchval
        if callable(v):
            return v(sql, *args)
        return v if v is not None else 99

    async def execute(self, sql, *args):
        self.sql.append(sql)
        self.args.append(args)
        s = self.exec_status
        return s(sql, *args) if callable(s) else s

    def wrote(self, needle: str) -> bool:
        return any(needle in s for s in self.sql)


class FakePool:
    def __init__(self, conn):
        self.conn = conn

    @asynccontextmanager
    async def acquire(self):
        yield self.conn
