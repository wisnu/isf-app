"""Daftar/detail batch ZIS Rutin (HC): status otorisasi dari `otorisasi.submission.result_entity_id`.

Regresi (issue #1): query memakai `h.submissionid`, kolom yang tidak ada di tabel legacy
`transaction.humancapitalbatch` → 500 di halaman Daftar Upload ZIS Rutin. Batch HC baru dibuat
oleh dispatcher `hc_zis_upload` setelah approve, dan dispatcher mengembalikan `batch_id` sebagai
`result_entity_id`. Tanpa Postgres: pool di-monkeypatch.
"""

from __future__ import annotations

import pytest

from app.modules.finance.upload.hc_zis import service


class _FakePool:
    def __init__(self, row: dict | None):
        self.sql: list[str] = []
        self.row = row

    async def fetch(self, sql, *params):
        self.sql.append(sql)
        return [self.row] if self.row else []

    async def fetchval(self, sql, *params):
        self.sql.append(sql)
        return 1 if self.row else 0

    async def fetchrow(self, sql, *params):
        self.sql.append(sql)
        return self.row


ROW = {
    'batchid': 620, 'batchperioddesc': 'PERIODE OKTOBER 2026', 'tanggaltransaksi': '2026-10-23',
    'namafile': '', 'uploaduserid': 'ADM', 'uploaddate': '2026-11-18', 'grandtotal': 0,
    'totalrecord': 0, 'submissionid': 77, 'submission_status': 'AUTHORIZED',
}


def _assert_linked_by_result_entity(sql: str) -> None:
    assert 'h.submissionid' not in sql
    assert 'result_entity_id = h.batchid' in sql
    assert "entity_type = 'hc_zis_upload'" in sql


@pytest.mark.asyncio
async def test_list_batches_links_submission_by_result_entity(monkeypatch):
    pool = _FakePool(ROW)
    monkeypatch.setattr(service, 'get_pool', lambda: pool)
    rows, total = await service.list_batches(branch_code='')
    _assert_linked_by_result_entity(pool.sql[0])
    assert total == 1
    assert rows[0].submission_id == 77
    assert rows[0].submission_status == 'AUTHORIZED'


@pytest.mark.asyncio
async def test_get_batch_detail_links_submission_by_result_entity(monkeypatch):
    pool = _FakePool(None)
    monkeypatch.setattr(service, 'get_pool', lambda: pool)
    assert await service.get_batch_detail(620) is None
    _assert_linked_by_result_entity(pool.sql[0])
