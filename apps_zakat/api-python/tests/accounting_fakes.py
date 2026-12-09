"""Fake koneksi asyncpg berisi "buku besar mini" untuk menguji jalur posting jurnal
tanpa DB: kalender akuntansi, COA detail, accountinstance, cashaccount, produk/glinterface,
parameterjournal (salinan data `mziss_laz_dev` untuk kode 10/15/TI/C20).

Semua pemanggilan direkam (`conn.calls`), sehingga test bisa memeriksa argumen INSERT
`transaction.journalitem` (urutan kolom = `journal_writer.insert_journal_items`).
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import Any, Callable, Iterable

# Indeks argumen INSERT journalitem (lihat app/shared/accounting/journal_writer.py)
JI_JOURNAL, JI_NO, JI_GL, JI_DEBIT, JI_CREDIT, JI_DESC, JI_BRANCH, JI_CUR, JI_TYPE = range(9)
JI_KODE_KURS, JI_NILAI_KURS, JI_INSTANCE, JI_SUBACC, JI_SUBNAME = 9, 10, 11, 12, 13
JI_SOURCE_CLASS, JI_SOURCE_KEY = 18, 19

# parameterjournalitem (mziss_laz_dev, 2026-12-09)
PARAM_JOURNAL = {
    '10': [dict(parameterjournalitemid=1, accountbase='T', accountcode='', branchbase='A', basesign='P',
                currencybase='T', amountbase='Amount', ratebase='Rate', description='REKENING',
                issendjournaldescription=None)],
    '15': [dict(parameterjournalitemid=2, accountbase='T', accountcode='', branchbase='A', basesign='P',
                currencybase='T', amountbase='Amount', ratebase='Rate', description='REKENING',
                issendjournaldescription=None),
           dict(parameterjournalitemid=3, accountbase='P', accountcode='1910101', branchbase='A',
                basesign='N', currencybase='T', amountbase='Amount', ratebase='Rate',
                description='RAK OTOMATIS', issendjournaldescription=None)],
    'TI': [dict(parameterjournalitemid=4, accountbase='T', accountcode='', branchbase='A', basesign='P',
                currencybase='T', amountbase='Amount', ratebase='Rate', description='REKENING',
                issendjournaldescription=None)],
    'C10': [dict(parameterjournalitemid=6, accountbase='T', accountcode='', branchbase='A', basesign='P',
                 currencybase='A', amountbase='Amount', ratebase='Rate', description='REKENING',
                 issendjournaldescription=None),
            dict(parameterjournalitemid=8, accountbase='R', accountcode='AMIL_ZAKAT', branchbase='T',
                 basesign='P', currencybase='A', amountbase='AmilAmount', ratebase='Rate',
                 description='AMIL', issendjournaldescription=None),
            dict(parameterjournalitemid=53, accountbase='R', accountcode='PDG_ZAKAT', branchbase='T',
                 basesign='N', currencybase='A', amountbase='AmilAmount', ratebase='Rate',
                 description='PENGELUARAN PRODUK', issendjournaldescription=None)],
    'C20': [dict(parameterjournalitemid=205, accountbase='T', accountcode='', branchbase='T', basesign='P',
                 currencybase='T', amountbase='Amount', ratebase='Rate', description='REKENING',
                 issendjournaldescription=None),
            dict(parameterjournalitemid=206, accountbase='R', accountcode='PDG_PORSI_AMIL', branchbase='T',
                 basesign='N', currencybase='T', amountbase='Amount', ratebase='Rate',
                 description='PENYALURAN SUMBER DANA', issendjournaldescription=None)],
}


def _d(v: Any) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    return v


class FakeTx:
    def __init__(self, conn: 'FakeLedgerConn'):
        self.conn = conn

    async def __aenter__(self):
        self.conn.tx_depth += 1
        return self

    async def __aexit__(self, exc_type, exc, tb):
        self.conn.tx_depth -= 1
        self.conn.tx_log.append('rollback' if exc_type else 'commit')
        return False


class FakeLedgerConn:
    def __init__(
        self,
        *,
        active: date = date(2026, 1, 1),
        calendar: dict[date, str] | None = None,
        detail_accounts: Iterable[str] = (),
        instances: dict[tuple[str, str, str], int] | None = None,
        cash_gl: dict[str, str] | None = None,
        accounts: dict[str, dict] | None = None,
        products: dict[str, dict] | None = None,
        glinterface: dict[tuple[int, str], str] | None = None,
        identifiers: list[dict] | None = None,
        receivable_types: dict[str, str] | None = None,
        global_gl: dict[str, str] | None = None,
        rules: list[tuple[str, str, Any]] | None = None,
        nextvals: Iterable[int] | None = None,
    ):
        self.active = active
        # default: setiap tanggal >= active dianggap 'O' (hari aktif 'A'); < active 'C'
        self.calendar = calendar or {}
        self.detail_accounts = set(detail_accounts)
        self.instances = dict(instances or {})
        self.cash_gl = dict(cash_gl or {})
        self.accounts = dict(accounts or {})
        self.products = dict(products or {})
        self.glinterface = dict(glinterface or {})
        self.identifiers = list(identifiers or [])
        self.receivable_types = dict(receivable_types or {})
        self.global_gl = dict(global_gl or {
            'GLIEMP': '110201', 'GLIEXTDEB': '110201', 'GLICASHADV': '110602', 'GLIDISTCASHADV': '110301',
        })
        self.rules = list(rules or [])  # (kind, substring, value|callable(args))
        self._nextvals = iter(nextvals) if nextvals is not None else None
        self._seq = 1000
        self.calls: list[tuple[str, str, tuple]] = []
        self.tx_depth = 0
        self.tx_log: list[str] = []

    # ── API asyncpg ─────────────────────────────────────────────────────────
    def transaction(self):
        return FakeTx(self)

    async def execute(self, sql, *args, **kw):
        self.calls.append(('execute', sql, args))
        for kind, sub, val in self.rules:
            if kind == 'execute' and sub in sql:
                return val(args) if callable(val) else val
        return 'OK 1'

    async def fetchval(self, sql, *args, **kw):
        self.calls.append(('fetchval', sql, args))
        return self._answer('fetchval', sql, args)

    async def fetchrow(self, sql, *args, **kw):
        self.calls.append(('fetchrow', sql, args))
        return self._answer('fetchrow', sql, args)

    async def fetch(self, sql, *args, **kw):
        self.calls.append(('fetch', sql, args))
        res = self._answer('fetch', sql, args)
        return res if res is not None else []

    # ── helper test ─────────────────────────────────────────────────────────
    def executes(self, needle: str) -> list[tuple]:
        return [a for k, s, a in self.calls if k == 'execute' and needle in s]

    def journal_items(self) -> list[tuple]:
        return self.executes('INSERT INTO transaction.journalitem')

    def wrote_anything(self) -> bool:
        return any(k == 'execute' and ('INSERT' in s or 'UPDATE' in s or 'DELETE' in s)
                   for k, s, _ in self.calls)

    def status_of(self, d: date) -> str | None:
        if d in self.calendar:
            return self.calendar[d]
        if d == self.active:
            return 'A'
        if d.year < 2012 or d.year > 2028:
            return None
        return 'C' if d < self.active else 'O'

    # ── jawaban query ───────────────────────────────────────────────────────
    def _answer(self, kind: str, sql: str, args: tuple):
        for k, sub, val in self.rules:
            if k == kind and sub in sql:
                return val(args) if callable(val) else val

        if 'nextval(' in sql:
            if self._nextvals is not None:
                try:
                    return next(self._nextvals)
                except StopIteration:
                    pass
            self._seq += 1
            return self._seq

        if 'FROM transaction.accountingday' in sql and 'WHERE datevalue = $1' in sql:
            d = _d(args[0])
            st = self.status_of(d)
            if st is None:
                return None
            return {'periode_status': st, 'isworkday': 'T', 'periode_code': d.day,
                    'fl_accountingperiode': d.month, 'fl_accountingyear': str(d.year)}
        if 'FROM transaction.accountingday' in sql and "periode_status = 'A'" in sql:
            return self.active

        if 'FROM transaction.cashaccount WHERE accountno = $1' in sql and 'accountinterface' in sql:
            return self.cash_gl.get(args[0])
        if 'FROM transaction.financialaccount WHERE accountno = $1' in sql and 'branchcode, accountname' in sql:
            a = self.accounts.get(args[0])
            if a is None:
                return None
            return {'branchcode': a.get('branch', '001'), 'accountname': a.get('name', args[0]),
                    'currencycode': 'IDR'}
        if 'FROM transaction.productaccount pa' in sql and 'JOIN transaction.product p' in sql \
                and 'WHERE pa.accountno = $1' in sql:
            return self.products.get(args[0])
        if 'FROM transaction.product p' in sql and 'LEFT JOIN transaction.glinterface g' in sql:
            pid, code = args
            prod = next((p for p in self.products.values() if p['productid'] == pid), None)
            if prod is None:
                return None
            return {'accountcode': self.glinterface.get((pid, code)), 'productcode': prod['productcode']}
        if 'FROM transaction.glinterfaceidentifier' in sql:
            for it in self.identifiers:
                if 'ashnaf = $2' in sql:
                    fc, ash, pc, pt = args
                    if (it['fundcategory'], it.get('ashnaf'), it['programcategory'], it['programtype']) == (fc, ash, pc, pt):
                        return {'interfacecode': it['interfacecode']}
                else:
                    fc, pc, pt = args
                    if (it['fundcategory'], it['programcategory'], it['programtype']) == (fc, pc, pt):
                        return {'interfacecode': it['interfacecode']}
            return None
        if 'FROM transaction.globalglinterface' in sql:
            return self.global_gl.get(args[0])
        if 'accountreceivabletype FROM transaction.accountreceivable' in sql:
            return self.receivable_types.get(args[0])
        if 'is_cash' in sql and 'is_ar' in sql:
            return {'is_cash': 1 if args[0] in self.cash_gl else None,
                    'is_ar': 1 if args[0] in self.receivable_types else None}
        if 'FROM transaction.parameterjournalitem' in sql:
            return PARAM_JOURNAL.get(args[0], [])
        if 'FROM transaction.account' in sql and "is_detail = 'T'" in sql and 'ANY(' in sql:
            return [{'account_code': c} for c in args[0] if c in self.detail_accounts]
        if 'FROM transaction.accountinstance ai' in sql and 'unnest(' in sql:
            out = []
            for acc, br, cur in zip(*args):
                iid = self.instances.get((acc, br, cur))
                if iid:
                    out.append({'account_code': acc, 'branch_code': br, 'currency_code': cur,
                                'accountinstance_id': iid})
            return out
        if kind == 'fetch':
            return []
        return None


class FakePool:
    def __init__(self, conn: FakeLedgerConn):
        self.conn = conn

    def acquire(self):
        conn = self.conn

        @asynccontextmanager
        async def _cm():
            yield conn

        return _cm()


def install_pool(monkeypatch, module, conn: FakeLedgerConn, attr: str = 'get_pool') -> None:
    pool = FakePool(conn)
    monkeypatch.setattr(module, attr, lambda: pool)


def standard_ledger(**overrides) -> FakeLedgerConn:
    """Ledger contoh (mirip dev): kas 110101/110113, produk zakat & infaq, penyaluran."""
    accounts = {
        'BC.001.IDR': {'branch': '001', 'name': 'Bank BCA'},
        'KC.001.IDR': {'branch': '001', 'name': 'Kas Cabang'},
        'BK.001.AMIL': {'branch': '001', 'name': 'Bank Amil'},
        'P01.001.IDR': {'branch': '001', 'name': 'Zakat Profesi'},
        'P02.001.IDR': {'branch': '001', 'name': 'Infaq'},
        'D01.001.IDR': {'branch': '001', 'name': 'Program Ekonomi'},
        'CA.001.IDR.E1': {'branch': '001', 'name': 'UM Budi'},
        'AR.001.IDR.E1': {'branch': '001', 'name': 'Piutang Budi'},
        'EXT.AR.0000042': {'branch': '001', 'name': 'CV Mitra'},
    }
    products = {
        'P01.001.IDR': {'productid': 11, 'productcode': 'P01', 'fundcategory': 'Z',
                        'programcategory': None, 'programtype': None},
        'P02.001.IDR': {'productid': 12, 'productcode': 'P02', 'fundcategory': 'I',
                        'programcategory': None, 'programtype': None},
        'D01.001.IDR': {'productid': 21, 'productcode': 'D01', 'fundcategory': 'Z',
                        'programcategory': 'EKO', 'programtype': 'P'},
    }
    glinterface = {
        (11, 'PHP_ZAKAT'): '410101', (12, 'PHP_INFAQ'): '420101',
        (11, 'PDG_ZAKAT_EKO_F'): '510101', (12, 'PDG_INFAQ_EKO'): '520101',
        (11, 'PDG_PORSI_AMIL'): '510336', (12, 'PDG_PORSI_AMIL'): '520207',
    }
    identifiers = [
        {'fundcategory': 'Z', 'ashnaf': 'F', 'programcategory': 'EKO', 'programtype': 'P',
         'interfacecode': 'PDG_ZAKAT_EKO_F'},
        {'fundcategory': 'I', 'ashnaf': None, 'programcategory': 'EKO', 'programtype': 'P',
         'interfacecode': 'PDG_INFAQ_EKO'},
    ]
    detail = {'110101', '110102', '110113', '110201', '110602', '410101', '420101', '510101',
              '520101', '510336', '520207', '430201', '550101', '510121', '120203'}
    inst = {}
    n = 1
    for acc in sorted(detail):
        for br in ('001', '002'):
            inst[(acc, br, 'IDR')] = n
            n += 1
    cfg = dict(
        detail_accounts=detail,
        instances=inst,
        cash_gl={'BC.001.IDR': '110101', 'KC.001.IDR': '110102', 'BK.001.AMIL': '110113'},
        accounts=accounts,
        products=products,
        glinterface=glinterface,
        identifiers=identifiers,
        receivable_types={'CA.001.IDR.E1': 'C', 'AR.001.IDR.E1': 'E', 'EXT.AR.0000042': 'D'},
    )
    cfg.update(overrides)
    return FakeLedgerConn(**cfg)


Rule = tuple[str, str, Any]
Answer = Callable[[tuple], Any]
