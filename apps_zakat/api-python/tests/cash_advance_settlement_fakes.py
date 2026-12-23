"""Fake koneksi asyncpg + stub akuntansi untuk menguji LPJ Uang Muka tanpa DB.

Dispatcher dijalankan penuh (urutan INSERT/UPDATE direkam di `conn.executed`); mesin jurnal
(`build_lines`/`write_journal`/GL) di-stub — kebenarannya diuji di test shared accounting.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from decimal import Decimal

from app.modules.finance.transaction.cash_advance_settlement import service

CA_ITEM_ID = 5001


def ca_row(**over) -> dict:
    row = {
        'transactionitemid': CA_ITEM_ID, 'employee_accountno': 'UM.E0012', 'returntransactionitemid': None,
        'fundentity': 2, 'ref_amount': Decimal('6000000.00'), 'ca_transactionid': 900,
        'ca_transactionno': 'KK-2026-001-LAZ-0001800', 'ca_branchcode': '001', 'ca_authstatus': 'T',
        'ca_transactioncode': 'CA', 'employeeid': 'E0012',
    }
    row.update(over)
    return row


def cash_row(**over) -> dict:
    row = {
        'accountno': 'KAS.001', 'cashcode': 'LAZ', 'isamilaccount': 'F', 'fundcategory': 'T',
        'productid': 7, 'branchcode': '001', 'currencycode': 'IDR', 'status': 'A', 'accountname': 'Kas Operasional',
    }
    row.update(over)
    return row


PRODUCTS = {
    'PRD.001': {'accountno': 'PRD.001', 'accountname': 'Program X', 'productid': 11, 'productcode': 'PX', 'fundcategory': 'Z'},
}
GL = {'530310': 'Biaya Perjalanan'}


class FakeConn:
    def __init__(self, *, ca=None, cash=None, budget_id=None, fund_ok=True, products=None, gl=None,
                 mark_result='UPDATE 1', employee_name='Budi Santoso') -> None:
        self.ca = ca if ca is not None else ca_row()
        self.cash = cash if cash is not None else cash_row()
        self.budget_id = budget_id
        self.fund_ok = fund_ok
        self.products = PRODUCTS if products is None else products
        self.gl = GL if gl is None else gl
        self.mark_result = mark_result
        self.employee_name = employee_name
        self.executed: list[tuple[str, tuple]] = []
        self.queries: list[tuple[str, tuple]] = []
        self._seq = 7000

    @asynccontextmanager
    async def transaction(self):
        yield

    async def fetchrow(self, sql, *args):
        self.queries.append((sql, args))
        if 'FROM transaction.accounttransactionitem ati' in sql:
            return self.ca
        if 'FROM transaction.cashaccount ca' in sql:
            return self.cash
        return None

    async def fetchval(self, sql, *args):
        self.queries.append((sql, args))
        if 'nextval' in sql:
            self._seq += 1
            return self._seq
        if 'FROM transaction.productaccount pa' in sql:
            return 1 if self.fund_ok else None
        if 'personalia.employee' in sql:
            return self.employee_name
        if 'FROM transaction.budgettransaction' in sql:
            return self.budget_id
        if 'FROM transaction.budget ' in sql:
            return self.budget_id
        return None

    async def fetch(self, sql, *args):
        self.queries.append((sql, args))
        if 'FROM transaction.productaccount pa' in sql:
            return [self.products[a] for a in args[0] if a in self.products]
        if 'FROM transaction.account' in sql:
            return [{'account_code': c, 'account_name': self.gl[c]} for c in args[0] if c in self.gl]
        return []

    async def execute(self, sql, *args):
        self.executed.append((' '.join(sql.split()), args))
        if 'SET returntransactionitemid' in sql:
            return self.mark_result
        return 'OK'


class FakePool:
    def __init__(self, conn: FakeConn) -> None:
        self.conn = conn

    @asynccontextmanager
    async def acquire(self):
        yield self.conn


def install(monkeypatch, conn: FakeConn) -> dict:
    """Pasang pool palsu + stub akuntansi; return `state` (posting_items, gl_distribution_calls)."""
    state: dict = {'posting_items': [], 'dist_calls': [], 'journal_written': False}

    async def _open(c, d):
        return 'PERIOD'

    async def _gl_recv(c, acct):
        return 'GL-UM'

    async def _gl_cash(c, acct):
        return 'GL-KAS'

    async def _gl_dist(c, fund, prod, ashnaf):
        state['dist_calls'].append((fund, prod, ashnaf))
        return 'GL-DIST'

    async def _info(c, acct):
        return {'branch_code': '001', 'account_name': f'Nama {acct}', 'currency_code': 'IDR'}

    async def _build(c, items, *, tx_branch_code):
        state['posting_items'] = list(items)
        return ['LINE']

    async def _write(c, **kw):
        state['journal_written'] = True

    monkeypatch.setattr(service, 'get_pool', lambda: FakePool(conn))
    monkeypatch.setattr(service, 'assert_posting_date_open', _open)
    monkeypatch.setattr(service, 'gl_for_receivable', _gl_recv)
    monkeypatch.setattr(service, 'gl_for_cash_account', _gl_cash)
    monkeypatch.setattr(service, 'gl_for_distribution', _gl_dist)
    monkeypatch.setattr(service, 'account_info', _info)
    monkeypatch.setattr(service, 'build_lines', _build)
    monkeypatch.setattr(service, 'write_journal', _write)
    return state


def base_payload(**over) -> dict:
    p = {
        'actual_date': '2026-12-24', 'employee_id': 'E0012', 'employee_name': 'Budi',
        'ref_transaction_no': 'IGNORED', 'ref_transaction_item_id': CA_ITEM_ID,
        'cash_account_no': 'KAS.001', 'fund_account_no': 'SD.001', 'reference_no': 'KWT-1',
        'description': 'LPJ kegiatan', 'paid_to': '', 'items': [],
    }
    p.update(over)
    return p


def item_d(amount=2163000, **over) -> dict:
    d = {'item_type': 'D', 'product_account_no': 'PRD.001', 'ashnaf': 'S', 'fund_entity': 1,
         'amount': amount, 'description': 'Penyaluran'}
    d.update(over)
    return d


def item_g(amount=5981800, **over) -> dict:
    g = {'item_type': 'G', 'gl_code': '530310', 'amount': amount, 'description': 'Biaya perjalanan'}
    g.update(over)
    return g


def inserts(conn: FakeConn, table: str) -> list[tuple[str, tuple]]:
    return [e for e in conn.executed if e[0].startswith(f'INSERT INTO transaction.{table}')]
