"""Regresi K4: INSERT transaction.transaction dari upload HC-ZIS & Multi Bank harus
authstatus='T' (terotorisasi, sama dengan alur lain), header batch tetap 'A'."""
from __future__ import annotations

import re
from contextlib import asynccontextmanager
from datetime import date

import pytest

from app.modules.finance.upload.hc_zis import commit as hc
from app.modules.finance.upload.zis_multi_bank import commit as mb


class _Row(dict):
    pass


class FakeConn:
    def __init__(self):
        self.executed: list[tuple[str, tuple]] = []
        self._n = 1000

    @asynccontextmanager
    async def transaction(self):
        yield

    async def fetchval(self, sql, *a):
        self._n += 1
        return self._n

    async def fetchrow(self, sql, *a):
        return _Row(accountno='CASH-1', cashcode='KM', donorid=1, donorno='D1', donorname='X')

    async def execute(self, sql, *a):
        self.executed.append((sql, a))


class FakePool:
    def __init__(self, conn):
        self.conn = conn

    @asynccontextmanager
    async def acquire(self):
        yield self.conn


def _tx_insert(conn: FakeConn) -> tuple[str, tuple]:
    hits = [e for e in conn.executed if 'INSERT INTO transaction.transaction\n' in e[0]
            or re.search(r'INSERT INTO transaction\.transaction\s*\(', e[0])]
    assert len(hits) == 1
    return hits[0]


def _values_by_column(sql: str) -> dict[str, str]:
    cols = re.search(r'transaction\.transaction\s*\((.*?)\)\s*VALUES', sql, re.S).group(1)
    cols = [c.strip() for c in cols.split(',')]
    vals = re.search(r'VALUES\s*\((.*)\)', sql, re.S).group(1)
    vals = [v.strip() for v in vals.split(',')]
    assert len(cols) == len(vals)
    return dict(zip(cols, vals))


async def _async(v):
    return v


@pytest.mark.asyncio
async def test_hc_zis_transaction_insert_authstatus_T(monkeypatch):
    conn = FakeConn()

    async def ok(*a, **k):
        return {'branch_code': '001', 'account_name': 'N'}

    async def gl(*a, **k):
        return '110101'

    async def none(*a, **k):
        return None

    async def coll(*a, **k):
        return 'COLL-1'

    async def lines(*a, **k):
        return []

    monkeypatch.setattr(hc, 'assert_posting_date_open', lambda *a, **k: _async({}))
    monkeypatch.setattr(hc, '_collection_account', coll)
    monkeypatch.setattr(hc, 'gl_for_cash_account', gl)
    monkeypatch.setattr(hc, 'gl_for_collection', gl)
    monkeypatch.setattr(hc, 'account_info', ok)
    monkeypatch.setattr(hc, 'build_lines', lines)
    monkeypatch.setattr(hc, 'write_journal', none)
    monkeypatch.setattr(hc, '_upsert_donor_total_fund', none)

    await hc._commit_hc_item(
        conn, {'name': 'BUDI', 'amountzakat': 100000, 'batchitemid': 1},
        donor_id=5, branch_code='001', inputer='U', bank_params={'BANKZAKAT': 'B1'},
        year=2026, batch_id=9, tx_date=date(2026, 12, 1),
    )
    sql, _ = _tx_insert(conn)
    v = _values_by_column(sql)
    assert v['authstatus'] == "'T'"
    assert v['isposted'] == "'T'"
    assert v['channelcode'] == "'A'"  # kolom lain bernilai 'A' tidak berubah


@pytest.mark.asyncio
async def test_multi_bank_transaction_insert_authstatus_T_header_batch_A(monkeypatch):
    conn = FakeConn()

    async def ok(*a, **k):
        return {'branch_code': '001', 'account_name': 'N'}

    async def gl(*a, **k):
        return '110101'

    async def none(*a, **k):
        return None

    async def lines(*a, **k):
        return []

    async def default_donor(c):
        return (1, 'D1', 'HAMBA ALLAH')

    async def bank(c, no):
        return {'accountno': 'CASH-1', 'cashcode': 'KM'}

    async def prod(c, pid, br):
        return {'accountno': 'COLL-1', 'fundcategory': 'Z'}

    monkeypatch.setattr(mb, 'get_pool', lambda: FakePool(conn))
    monkeypatch.setattr(mb, 'assert_posting_date_open', lambda *a, **k: _async({}))
    monkeypatch.setattr(mb, '_get_default_donor', default_donor)
    monkeypatch.setattr(mb, '_resolve_bank_account', bank)
    monkeypatch.setattr(mb, '_resolve_product_account', prod)
    monkeypatch.setattr(mb, 'gl_for_cash_account', gl)
    monkeypatch.setattr(mb, 'gl_for_collection', gl)
    monkeypatch.setattr(mb, 'account_info', ok)
    monkeypatch.setattr(mb, 'build_lines', lines)
    monkeypatch.setattr(mb, 'write_journal', none)
    monkeypatch.setattr(mb, '_upsert_donor_total_fund', none)
    monkeypatch.setattr(mb, 'validate_row_amounts', lambda r: None)

    row = {
        'row_no': 1, 'transaction_date': '2026-12-01', 'bank_account_no': '111',
        'amount': 1000, 'is_donor_registered': 'T', 'donor_id': 7,
        'description': 'x', 'reference_no': 'R', 'amount_zakat_profesi': 1000,
    }
    field = next(f for _k, f, _c in mb.PRODUCT_COLUMN_MAP)
    row[field] = 1000
    await mb.create_from_payload({'rows': [row], 'filename': 'a.xlsx'}, 'U', '001')

    sql, _ = _tx_insert(conn)
    v = _values_by_column(sql)
    assert v['authstatus'] == "'T'"
    assert v['isposted'] == "'T'"
    assert v['channelcode'] == "'A'"

    hdr = [e for e in conn.executed if 'INSERT INTO transaction.batchupload\n' in e[0]
           or re.search(r'INSERT INTO transaction\.batchupload\s*\(', e[0])]
    assert len(hdr) == 1
    assert "'M', 'A')" in hdr[0][0]  # header batch tetap authstatus 'A'
