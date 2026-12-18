"""Display-resolver otorisasi — label tampilan `payload._display` (kontrak v1) di-resolve SERVER.

Payload modul transaksi hanya berisi kode. Nama yang dikirim klien tidak boleh dipercaya, jadi saat
submit server me-resolve label dari kode (query batch `= ANY($1)`) dan menyimpannya di
`payload['_display'] = {'v': 1, 'resolved_at': ..., 'labels': {namespace: {kode: nama}}}`.

Kontrak FE: `web-vue/.../authorization/payload/display.ts`. Semua key & nilai berupa string.
Kode yang tidak ter-resolve tidak dimuat. Pencarian nama TIDAK dibatasi cabang (nama master global).

Resolver: `fn(conn, payload, branch_code) -> dict[namespace, dict[kode, nama]]`.
"""
from __future__ import annotations

import logging
from typing import Any, Callable

logger = logging.getLogger(__name__)

NAMESPACES = ('account', 'cash_account', 'product', 'donor', 'employee', 'debtor', 'budget', 'branch')


class Wants:
    """Kumpulan kode yang perlu di-resolve, per namespace."""

    def __init__(self) -> None:
        self.codes: dict[str, set[str]] = {ns: set() for ns in NAMESPACES}
        self.debtor_types: dict[str, str] = {}

    def add(self, ns: str, code: Any, *, positive_int: bool = False) -> None:
        if code is None or isinstance(code, bool):
            return
        s = str(code).strip()
        if not s:
            return
        if positive_int:
            try:
                if int(s) <= 0:
                    return
            except ValueError:
                return
            s = str(int(s))
        self.codes[ns].add(s)


def _items(payload: dict) -> list[dict]:
    raw = payload.get('items')
    return [i for i in raw if isinstance(i, dict)] if isinstance(raw, list) else []


# ── Extractor per entity_type (murni: payload → Wants) ─────────────────────────

def _w_penghimpunan(p: dict, w: Wants) -> None:
    w.add('cash_account', p.get('payment_account_no'))
    w.add('donor', p.get('donor_id'), positive_int=True)
    w.add('branch', p.get('product_branch_code'))
    for it in _items(p):
        w.add('product', it.get('product_id'), positive_int=True)
        w.add('account', it.get('account_no'))


def _w_penyaluran(p: dict, w: Wants) -> None:
    w.add('cash_account', p.get('payment_account_no'))
    w.add('account', p.get('fund_account_no'))
    w.add('donor', p.get('donor_id'), positive_int=True)
    w.add('branch', p.get('product_branch_code'))
    for it in _items(p):
        w.add('product', it.get('product_id'), positive_int=True)
        w.add('account', it.get('account_no'))
        w.add('account', it.get('dist_item_account'))
        w.add('budget', it.get('budget_id'), positive_int=True)


def _w_transaksi_umum(p: dict, w: Wants) -> None:
    for it in _items(p):
        t = it.get('item_type')
        if t == 'G':
            w.add('account', it.get('account_code'))
        elif t == 'B':
            w.add('cash_account', it.get('account_no'))
            w.add('account', it.get('account_no'))
        elif t == 'C':
            w.add('account', it.get('product_account_no'))
            w.add('donor', it.get('donor_id'), positive_int=True)
        elif t == 'D':
            w.add('account', it.get('dist_account_no'))
            w.add('account', it.get('fund_account_no'))


def _w_transfer(p: dict, w: Wants) -> None:
    w.add('cash_account', p.get('source_account_no'))
    w.add('cash_account', p.get('dest_account_no'))


def _w_uang_muka(p: dict, w: Wants) -> None:
    w.add('employee', p.get('employee_id'), positive_int=True)
    w.add('cash_account', p.get('cash_account_no'))
    w.add('budget', p.get('budget_id'), positive_int=True)


def _w_uang_muka_pengembalian(p: dict, w: Wants) -> None:
    w.add('employee', p.get('employee_id'), positive_int=True)
    w.add('cash_account', p.get('cash_account_no'))


def _w_piutang(p: dict, w: Wants) -> None:
    did = p.get('debtor_id')
    w.add('debtor', did, positive_int=True)
    dtype = str(p.get('debtor_type') or '').strip().upper()
    if dtype in ('E', 'X') and did not in (None, ''):
        try:
            w.debtor_types[str(int(did))] = dtype
        except (TypeError, ValueError):
            pass
    w.add('cash_account', p.get('cash_account_no'))
    w.add('account', p.get('gl_account_code'))


def _w_amil(p: dict, w: Wants) -> None:
    w.add('cash_account', p.get('bank_account_no'))
    w.add('cash_account', p.get('petty_cash_account_no'))
    for it in _items(p):
        w.add('account', it.get('account_code'))
        w.add('cash_account', it.get('cash_account_no'))
        w.add('account', it.get('fund_account_no'))
        w.add('budget', it.get('budget_id'), positive_int=True)


# ── Query batch per namespace ──────────────────────────────────────────────────

async def _fetch_labels(conn: Any, w: Wants) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}

    def put(ns: str, code: Any, name: Any) -> None:
        if code is None or name is None:
            return
        n = str(name).strip()
        if n:
            out.setdefault(ns, {})[str(code).strip()] = n

    want = w.codes

    if want['account']:
        try:
            codes = sorted(want['account'])
            for r in await conn.fetch(
                "SELECT accountno, accountname FROM transaction.financialaccount WHERE accountno = ANY($1)",
                codes,
            ):
                put('account', r['accountno'], r['accountname'])
            missing = [c for c in codes if c not in out.get('account', {})]
            if missing:  # COA GL (akun ledger) yang bukan financialaccount
                for r in await conn.fetch(
                    "SELECT account_code, account_name FROM transaction.account WHERE account_code = ANY($1)",
                    missing,
                ):
                    put('account', r['account_code'], r['account_name'])
        except Exception as exc:  # noqa: BLE001 — satu namespace gagal tidak menghapus label lain
            logger.warning('display label %s gagal: %s', 'account', type(exc).__name__)

    if want['cash_account']:
        try:
            # Kode rekening kas/bank = cashaccount.accountno (lihat lookup transfer antar rekening).
            for r in await conn.fetch(
                """SELECT ca.accountno, fa.accountname
                   FROM transaction.cashaccount ca
                   JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
                   WHERE ca.accountno = ANY($1)""",
                sorted(want['cash_account']),
            ):
                put('cash_account', r['accountno'], r['accountname'])
        except Exception as exc:  # noqa: BLE001 — satu namespace gagal tidak menghapus label lain
            logger.warning('display label %s gagal: %s', 'cash_account', type(exc).__name__)

    if want['product']:
        try:
            for r in await conn.fetch(
                "SELECT productid, productname FROM transaction.product WHERE productid = ANY($1)",
                sorted(int(c) for c in want['product']),
            ):
                put('product', r['productid'], r['productname'])
        except Exception as exc:  # noqa: BLE001 — satu namespace gagal tidak menghapus label lain
            logger.warning('display label %s gagal: %s', 'product', type(exc).__name__)

    if want['donor']:
        try:
            for r in await conn.fetch(
                "SELECT donorid, donorname FROM fund.donor WHERE donorid = ANY($1)",
                sorted(int(c) for c in want['donor']),
            ):
                put('donor', r['donorid'], r['donorname'])
        except Exception as exc:  # noqa: BLE001 — satu namespace gagal tidak menghapus label lain
            logger.warning('display label %s gagal: %s', 'donor', type(exc).__name__)

    if want['employee']:
        try:
            for r in await conn.fetch(
                """SELECT employeeid, COALESCE(NULLIF(TRIM(namaemployee), ''), nama_lengkap) AS employeename
                   FROM enterprise.employee WHERE employeeid = ANY($1)""",
                sorted(int(c) for c in want['employee']),
            ):
                put('employee', r['employeeid'], r['employeename'])
        except Exception as exc:  # noqa: BLE001 — satu namespace gagal tidak menghapus label lain
            logger.warning('display label %s gagal: %s', 'employee', type(exc).__name__)

    if want['debtor']:
        try:
            by_id: dict[str, list[tuple[str, str]]] = {}
            for r in await conn.fetch(
                "SELECT debtorid, debtortype, debtorname FROM transaction.debtor_all WHERE debtorid = ANY($1)",
                sorted(int(c) for c in want['debtor']),
            ):
                by_id.setdefault(str(r['debtorid']), []).append((str(r['debtortype']), r['debtorname']))
            for did, rows in by_id.items():
                hint = w.debtor_types.get(did)
                if hint:
                    rows = [x for x in rows if x[0] == hint]
                # id ambigu antar tipe (E/X) tanpa petunjuk → jangan menebak
                if len(rows) == 1:
                    put('debtor', did, rows[0][1])
        except Exception as exc:  # noqa: BLE001 — satu namespace gagal tidak menghapus label lain
            logger.warning('display label %s gagal: %s', 'debtor', type(exc).__name__)

    if want['budget']:
        try:
            for r in await conn.fetch(
                "SELECT budgetid, budgetcode, itemname FROM transaction.budget WHERE budgetid = ANY($1)",
                sorted(int(c) for c in want['budget']),
            ):
                code = (r['budgetcode'] or '').strip()
                desc = (r['itemname'] or '').strip()
                put('budget', r['budgetid'], f'{code} — {desc}' if code and desc else (code or desc))
        except Exception as exc:  # noqa: BLE001 — satu namespace gagal tidak menghapus label lain
            logger.warning('display label %s gagal: %s', 'budget', type(exc).__name__)

    if want['branch']:
        try:
            for r in await conn.fetch(
                "SELECT branchcode, branchname FROM transaction.branch WHERE branchcode = ANY($1)",
                sorted(want['branch']),
            ):
                put('branch', r['branchcode'], r['branchname'])
        except Exception as exc:  # noqa: BLE001 — satu namespace gagal tidak menghapus label lain
            logger.warning('display label %s gagal: %s', 'branch', type(exc).__name__)

    return out


def make_resolver(extract: Callable[[dict, Wants], None]) -> Callable[..., Any]:
    async def resolver(conn: Any, payload: dict, branch_code: str | None) -> dict[str, dict[str, str]]:
        w = Wants()
        extract(payload, w)
        w.add('branch', branch_code)
        return await _fetch_labels(conn, w)
    return resolver


_EXTRACTORS: dict[str, Callable[[dict, Wants], None]] = {
    'penghimpunan': _w_penghimpunan,
    'penyaluran': _w_penyaluran,
    'transaksi_umum': _w_transaksi_umum,
    'transfer_antar_rekening': _w_transfer,
    'uang_muka': _w_uang_muka,
    'uang_muka_pengembalian': _w_uang_muka_pengembalian,
    'piutang': _w_piutang,
    'amil_income': _w_amil,
    'amil_expense': _w_amil,
}


def register_defaults(register: Callable[[str, Any], None]) -> None:
    for entity_type, extract in _EXTRACTORS.items():
        register(entity_type, make_resolver(extract))
