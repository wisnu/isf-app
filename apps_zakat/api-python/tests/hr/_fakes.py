"""Fake DB bersama untuk tests karyawan (handler SQL sederhana, mencatat statement tulis)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any, Callable


class FakeDB:
    """`handler(sql, args) -> row | list | None`. Statement tulis dicatat di `writes`."""

    def __init__(self, handler: Callable[[str, tuple], Any] | None = None) -> None:
        self.handler = handler or (lambda sql, args: None)
        self.writes: list[tuple[str, tuple]] = []
        self.reads: list[tuple[str, tuple]] = []
        self.ids: list[str] = []
        self._counter: dict[str, int] = {}

    def install(self, monkeypatch, *modules) -> None:
        async def fetch_one(sql, *args, conn=None):
            self.reads.append((sql, args))
            r = self.handler(sql, args)
            return r[0] if isinstance(r, list) and r else (None if isinstance(r, list) else r)

        async def fetch_all(sql, *args, conn=None):
            self.reads.append((sql, args))
            r = self.handler(sql, args)
            return r if isinstance(r, list) else ([r] if r else [])

        async def execute(sql, *args, conn=None):
            if "pg_advisory" not in sql:
                self.writes.append((sql, args))

        @asynccontextmanager
        async def transaction():
            yield object()

        async def next_id(conn, alias):
            self.ids.append(alias)
            self._counter[alias] = self._counter.get(alias, 100) + 1
            return self._counter[alias]

        for mod in modules:
            for name, fn in (
                ("fetch_one", fetch_one), ("fetch_all", fetch_all), ("execute", execute),
                ("transaction", transaction), ("next_id", next_id),
            ):
                if hasattr(mod, name):
                    monkeypatch.setattr(mod, name, fn)

    def wrote(self, prefix: str) -> list[tuple[str, tuple]]:
        return [w for w in self.writes if w[0].lstrip().startswith(prefix)]
