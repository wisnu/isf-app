"""Uang Muka: lookup karyawan memakai personalia (employeeid varchar) + employee_id bertipe string."""

from __future__ import annotations

import asyncio

import pytest
from pydantic import ValidationError

from app.modules.finance.transaction.cash_advance import service, schema
from app.modules.finance.transaction.cash_advance_settlement import schema as settlement_schema
from app.modules.finance.monitoring.authorization import display


class _FakePool:
    def __init__(self) -> None:
        self.sql = ''
        self.args: tuple = ()

    async def fetch(self, sql, *args):
        self.sql, self.args = sql, args
        return []


def _run_lookup(monkeypatch, **kw):
    pool = _FakePool()
    monkeypatch.setattr(service, 'get_pool', lambda: pool)
    asyncio.run(service.lookup_employee(**kw))
    return pool


def test_lookup_uses_personalia_not_enterprise(monkeypatch):
    p = _run_lookup(monkeypatch, search='yas', branch_code='001')
    assert 'personalia.employee' in p.sql and 'personalia.individu' in p.sql
    assert 'enterprise.employee' not in p.sql
    assert '::' not in p.sql
    assert "e.isactive = 'T'" in p.sql
    assert 'i.branchcode = $2' in p.sql
    assert p.args == ('%yas%', '001')


def test_lookup_include_inactive_for_lpj(monkeypatch):
    p = _run_lookup(monkeypatch, active_only=False)
    assert 'isactive' not in p.sql
    assert 'WHERE' not in p.sql
    assert p.args == ()


def test_lookup_escapes_like_wildcards(monkeypatch):
    p = _run_lookup(monkeypatch, search='a%b_c')
    assert p.args == ('%a\\%b\\_c%',)


def test_employee_id_is_string_in_schemas():
    base = dict(actual_date='2026-12-01', employee_name='X', cash_account_no='K', amount=1)
    assert schema.CashAdvanceCreate(employee_id='908081984', **base).employee_id == '908081984'
    # id numerik dari klien lama ditolak (strict-ish: pydantic v2 tidak mengkoersi int → str)
    with pytest.raises(ValidationError):
        schema.CashAdvanceCreate(employee_id=908081984, **base)
    assert settlement_schema.CashAdvanceSettlementCreate.model_fields['employee_id'].annotation is str
    assert schema.EmployeeLookupRow(employee_id='09', employee_name='A', employee_number='09').employee_id == '09'


def test_display_wants_keep_string_employee_id():
    w = display.Wants()
    display._w_uang_muka({'employee_id': '0908081984', 'cash_account_no': 'K'}, w)
    assert w.codes['employee'] == {'0908081984'}
