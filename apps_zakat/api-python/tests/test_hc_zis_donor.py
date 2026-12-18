"""Donor karyawan dispatcher ZIS Rutin (HC): paritas kolom legacy `fUploadHCTrans_data.py`.

Regresi (issue #1): `_get_or_create_donor` memakai kolom yang tidak ada (`personalnumber`,
`maritalstatus`, `position`, `organizationalunit`, `donor.created_at`) → UndefinedColumnError.
Tanpa Postgres: conn tiruan merekam SQL.
"""

from __future__ import annotations

from datetime import datetime

import pytest

from app.modules.finance.upload.hc_zis import commit


class _Conn:
    def __init__(self, existing: int | None = None):
        self.existing = existing
        self.executed: list[tuple[str, tuple]] = []
        self.fetched: list[str] = []

    async def fetchrow(self, sql, *args):
        self.fetched.append(sql)
        if 'custom_idgen' in sql:
            return {'last_id': 74296}
        return {'donorid': self.existing} if self.existing else None

    async def fetchval(self, sql, *args):
        return 900001

    async def execute(self, sql, *args):
        self.executed.append((sql, args))


ITEM = {
    'employeenumber': '1808435682', 'name': 'PUTRI', 'gender': 'P', 'maritalstatus': 'K',
    'birthdate': '1996-07-16', 'birthplace': 'LAMPUNG TIMUR', 'mobilephone': '0812 99265326',
    'position': 'SALES', 'organizationalunit': 'MORTGAGE', 'businessareadescription': 'KC BDG',
}


@pytest.mark.asyncio
async def test_existing_donor_matched_by_workidentitynumber():
    conn = _Conn(existing=42)
    assert await commit._get_or_create_donor(conn, ITEM, '001', 'RAIS') == 42
    assert 'workidentitynumber = $1' in conn.fetched[0]
    assert 'personalnumber' not in conn.fetched[0]
    assert conn.executed == []


@pytest.mark.asyncio
async def test_new_donor_uses_legacy_columns():
    conn = _Conn()
    donor_id = await commit._get_or_create_donor(conn, ITEM, '001', 'RAIS')
    assert donor_id == 900001
    donor_sql, donor_args = next(x for x in conn.executed if 'INSERT INTO fund.donor' in x[0])
    assert 'created_at' not in donor_sql and 'input_date' in donor_sql
    assert donor_args[1] == 'P0074297'  # custom_idgen DONOR/'P' + 1, 7 digit
    ind_sql, ind_args = next(x for x in conn.executed if 'INSERT INTO fund.individualdonor' in x[0])
    for col in ('maritalstate', 'workidentitynumber', 'workposition', 'workunit', 'workbusinessarea'):
        assert col in ind_sql
    for bad in ('personalnumber', 'maritalstatus', 'organizationalunit'):
        assert bad not in ind_sql
    assert ind_args[3] == datetime(1996, 7, 16)  # birthdate: timestamp, bukan str
    assert ind_args[9] == '081299265326'  # spasi nomor HP dibuang (legacy)
