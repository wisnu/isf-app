"""Hapus / ubah tanggal batch ZIS Rutin (HC): cakupan transaksi + tolak batch legacy (issue #1).

- Satu karyawan bisa menghasilkan beberapa transaksi (satu per dana) tetapi item hanya
  menyimpan satu transactionid → dispatcher harus mengambil transaksi dari
  `transaction.transaction` (batchid + SD002 + nomor BPZIS-), bukan dari item.
- Batch legacy (tanpa submission hc_zis_upload AUTHORIZED) ditolak sebelum menulis apa pun.
Tanpa Postgres: conn/pool tiruan.
"""

from __future__ import annotations

import pytest

from app.modules.finance.upload.hc_zis import commit


class _Conn:
    def __init__(self, new_app: bool, trx_ids: list[int]):
        self.new_app = new_app
        self.trx_ids = trx_ids
        self.sql: list[str] = []

    async def fetchval(self, sql, *args):
        self.sql.append(sql)
        if 'otorisasi.submission' in sql:
            return 1 if self.new_app else None
        return None

    async def fetch(self, sql, *args):
        self.sql.append(sql)
        if 'FROM transaction.transaction' in sql and 'BPZIS' in sql:
            return [{'transactionid': t} for t in self.trx_ids]
        return []

    async def execute(self, sql, *args):
        self.sql.append(sql)

    def transaction(self):
        conn = self

        class _Tx:
            async def __aenter__(self):
                return conn

            async def __aexit__(self, *exc):
                return False

        return _Tx()


class _Pool:
    def __init__(self, conn):
        self.conn = conn

    def acquire(self):
        conn = self.conn

        class _Acq:
            async def __aenter__(self):
                return conn

            async def __aexit__(self, *exc):
                return False

        return _Acq()


@pytest.mark.asyncio
async def test_batch_transaction_ids_keyed_by_bpzis_not_item():
    conn = _Conn(True, [11, 12, 13])
    assert await commit.batch_transaction_ids(conn, 622) == [11, 12, 13]
    sql = conn.sql[0]
    assert "transactioncode = 'SD002'" in sql and "LIKE 'BPZIS-%'" in sql
    assert 'humancapitalbatchitem' not in sql


@pytest.mark.parametrize('dispatcher, payload', [
    (commit.delete_from_payload, {'batch_id': 620}),
    (commit.update_date_from_payload, {'batch_id': 620, 'tanggal_baru': '2026-12-31'}),
])
@pytest.mark.asyncio
async def test_legacy_batch_rejected_before_any_write(monkeypatch, dispatcher, payload):
    conn = _Conn(False, [])
    monkeypatch.setattr(commit, 'get_pool', lambda: _Pool(conn))
    with pytest.raises(ValueError, match='legacy'):
        await dispatcher(payload, 'ADM', '001')
    assert not any(s.lstrip().upper().startswith(('DELETE', 'UPDATE')) for s in conn.sql)


@pytest.mark.asyncio
async def test_delete_reverses_every_batch_transaction(monkeypatch):
    conn = _Conn(True, [11, 12, 13])
    monkeypatch.setattr(commit, 'get_pool', lambda: _Pool(conn))

    async def _open(*_a, **_k):
        return {}

    monkeypatch.setattr(commit, 'assert_posting_date_open', _open)
    await commit.delete_from_payload({'batch_id': 622}, 'ADM', '001')
    deletes = [s for s in conn.sql if s.startswith('DELETE FROM transaction.transaction WHERE')]
    assert len(deletes) == 3
