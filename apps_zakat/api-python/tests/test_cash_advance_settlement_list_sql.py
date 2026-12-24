"""#46 — daftar LPJ Uang Muka: SELECT DISTINCT + ORDER BY harus memakai kolom di select list.

Postgres menolak `ORDER BY t.actualdate` bila select list hanya memuat
`CAST(t.actualdate AS VARCHAR) AS actual_date` (InvalidColumnReferenceError → 500).
"""

from __future__ import annotations

import asyncio
import re

from app.modules.finance.transaction.cash_advance_settlement import service


class _FakeDb:
    def __init__(self) -> None:
        self.sql: list[str] = []
        self.args: list[tuple] = []

    async def fetchval(self, sql, *args):
        self.sql.append(sql)
        return 0

    async def fetch(self, sql, *args):
        self.sql.append(sql)
        self.args.append(args)
        return []


def test_list_order_by_uses_selected_columns():
    db = _FakeDb()
    rows, total = asyncio.run(service.list_pengembalian(db, "001", date_from="2026-12-01", date_to="2026-12-22"))
    assert (rows, total) == ([], 0)

    list_sql = re.sub(r"--[^\n]*", "", db.sql[-1])  # abaikan komentar SQL
    assert "SELECT DISTINCT" in list_sql
    order_by = re.search(r"ORDER BY (.+?)\s+LIMIT", list_sql, re.S).group(1)
    select_list = list_sql.split("FROM", 1)[0]
    for expr in (e.strip().split()[0] for e in order_by.split(",")):
        assert re.search(rf"(AS\s+{re.escape(expr)}\b|\b{re.escape(expr)}\s*,|\.{re.escape(expr)}\b)", select_list), expr
    assert "t.actualdate DESC" not in order_by


def test_list_exposes_transaction_id_for_receipt_link():
    """Parity GAP-2: list view membaca `transaction_id` untuk tombol Cetak Kwitansi."""
    db = _FakeDb()
    asyncio.run(service.list_pengembalian(db, "001"))
    select_list = db.sql[-1].split("FROM", 1)[0]
    assert "t.transactionid AS transaction_id" in select_list
