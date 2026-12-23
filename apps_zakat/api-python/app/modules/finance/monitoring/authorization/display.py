"""Display-resolver otorisasi — label tampilan `payload._display` (kontrak v1) di-resolve SERVER.

Payload modul transaksi hanya berisi kode. Nama yang dikirim klien tidak boleh dipercaya, jadi saat
submit server me-resolve label dari kode (query batch `= ANY($1)`) dan menyimpannya di
`payload['_display'] = {'v': 1, 'resolved_at': ..., 'labels': {namespace: {kode: nama}}}`.

Kontrak FE: `web-vue/.../authorization/payload/display.ts`. Semua key & nilai berupa string.
Kode yang tidak ter-resolve tidak dimuat. Pencarian nama TIDAK dibatasi cabang (nama master global).

Resolver: `fn(conn, payload, branch_code) -> dict[namespace, dict[kode, nama]]`
atau tuple `(labels, before)` untuk entity update/delete. `before` = snapshot "sebelum" yang dibaca
SERVER dari DB (nilai saat ini objek target) → disimpan di `payload['_display']['before']`
(objek datar, key English snake_case, nilai string/angka/bool/None) agar otorisator melihat apa yang
diubah/dihapus tanpa mempercayai data kiriman klien.
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Awaitable, Callable

logger = logging.getLogger(__name__)

NAMESPACES = (
    'account', 'cash_account', 'product', 'donor', 'employee', 'debtor', 'budget', 'branch',
    # P2/P3: anggaran & rekening bank
    'budget_owner', 'budget_owner_code', 'budget_period', 'bank',
)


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
    w.add('employee', p.get('employee_id'))
    w.add('cash_account', p.get('cash_account_no'))
    w.add('budget', p.get('budget_id'), positive_int=True)


def _w_uang_muka_pengembalian(p: dict, w: Wants) -> None:
    w.add('employee', p.get('employee_id'))
    w.add('cash_account', p.get('cash_account_no'))
    w.add('account', p.get('fund_account_no'))
    for it in _items(p):
        w.add('account', it.get('gl_code'))
        w.add('account', it.get('product_account_no'))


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


# ── P2 anggaran / P3: extractor + snapshot "sebelum" ───────────────────────────

def _jsonable(v: Any) -> Any:
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, datetime):
        return v.date().isoformat() if v.time() == datetime.min.time() else v.isoformat(timespec='seconds')
    if isinstance(v, date):
        return v.isoformat()
    return str(v)


def _snapshot(row: Any, mapping: dict[str, str]) -> dict[str, Any] | None:
    """Ubah baris DB (kolom nyata) → dict English snake_case JSON-safe; None bila baris kosong."""
    if not row:
        return None
    return {out: _jsonable(row[col]) for out, col in mapping.items()}


def _int_id(v: Any) -> int | None:
    try:
        n = int(str(v).strip())
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def _w_budget_owner(p: dict, w: Wants) -> None:
    w.add('budget_owner', p.get('parent_owner_id'), positive_int=True)
    w.add('budget_owner', p.get('owner_id'), positive_int=True)


def _wb_budget_owner(b: dict, w: Wants) -> None:
    w.add('budget_owner', b.get('parent_owner_id'), positive_int=True)


async def _before_budget_owner(conn: Any, p: dict) -> dict | None:
    oid = _int_id(p.get('owner_id'))
    if p.get('action') not in ('edit', 'delete') or oid is None:
        return None
    rows = await conn.fetch(
        """SELECT ownerid, ownercode, ownername, is_detail, level, status, parentownerid
           FROM transaction.budgetowner WHERE ownerid = $1""",
        oid,
    )
    return _snapshot(rows[0] if rows else None, {
        'owner_id': 'ownerid', 'owner_code': 'ownercode', 'owner_name': 'ownername',
        'is_detail': 'is_detail', 'level': 'level', 'status': 'status', 'parent_owner_id': 'parentownerid',
    })


def _w_budget(p: dict, w: Wants) -> None:
    w.add('budget_owner', p.get('owner_id'), positive_int=True)
    w.add('budget_period', p.get('period_id'), positive_int=True)


def _wb_budget(b: dict, w: Wants) -> None:
    w.add('budget_owner', b.get('owner_id'), positive_int=True)
    w.add('budget_period', b.get('period_id'), positive_int=True)
    w.add('branch', b.get('branch_code'))


async def _before_budget(conn: Any, p: dict) -> dict | None:
    bid = _int_id(p.get('budget_id'))
    if bid is None:
        return None
    rows = await conn.fetch(
        """SELECT b.budgetid, b.periodid, b.ownerid, b.branchcode, b.budgetcode, b.amount,
                  bi.budgetitemdescription AS item_name, bp.budgetitemdescription AS item_group
           FROM transaction.budget b
           LEFT JOIN transaction.budgetitem bi ON bi.itemid = b.itemid
           LEFT JOIN transaction.budgetitem bp ON bp.itemid = bi.parentitemid
           WHERE b.budgetid = $1 AND b.budgettype = 'Y'""",
        bid,
    )
    return _snapshot(rows[0] if rows else None, {
        'budget_id': 'budgetid', 'budget_code': 'budgetcode', 'item_group': 'item_group',
        'item_name': 'item_name', 'amount': 'amount', 'owner_id': 'ownerid',
        'period_id': 'periodid', 'branch_code': 'branchcode',
    })


def _w_budget_import(p: dict, w: Wants) -> None:
    w.add('budget_period', p.get('period_id'), positive_int=True)
    rows = p.get('rows')
    for r in (rows if isinstance(rows, list) else []):
        if isinstance(r, dict):
            w.add('budget_owner_code', r.get('owner_code'))


def _w_bank(p: dict, w: Wants) -> None:
    w.add('bank', p.get('bank_code'))
    w.add('branch', p.get('branch_code'))
    w.add('product', p.get('product_id'), positive_int=True)
    w.add('account', p.get('account_interface'))


def _wb_bank(b: dict, w: Wants) -> None:
    w.add('bank', b.get('bank_code'))
    w.add('branch', b.get('branch_code'))
    w.add('product', b.get('product_id'), positive_int=True)
    w.add('account', b.get('account_interface'))


async def _before_bank(conn: Any, p: dict) -> dict | None:
    account_no = str(p.get('account_no') or '').strip()
    if p.get('action') not in ('edit', 'delete') or not account_no:
        return None
    rows = await conn.fetch(
        """SELECT fa.accountno, fa.accountname, fa.branchcode, fa.currencycode,
                  fa.openingdate, ca.bankaccountno, ca.bankcode, ca.accountinterface,
                  ca.cashcode, ca.productid, ca.isamilaccount
           FROM transaction.cashaccount ca
           JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
           WHERE ca.accountno = $1""",
        account_no,
    )
    snap = _snapshot(rows[0] if rows else None, {
        'account_no': 'accountno', 'account_name': 'accountname', 'branch_code': 'branchcode',
        'currency_code': 'currencycode', 'opening_date': 'openingdate',
        'bank_account_no': 'bankaccountno', 'bank_code': 'bankcode',
        'account_interface': 'accountinterface', 'cash_code': 'cashcode',
        'product_id': 'productid', 'is_amil_account': 'isamilaccount',
    })
    if snap is not None:
        snap['is_amil_account'] = snap.get('is_amil_account') == 'T'
    return snap


# [COA-KAS] coa — label induk/CPA (+ snapshot "sebelum" akun target untuk edit/hapus)
def _w_coa(p: dict, w: Wants) -> None:
    w.add('account', p.get('parent_account_code'))
    w.add('account', p.get('cpa_account_code'))


def _wb_coa(b: dict, w: Wants) -> None:
    w.add('account', b.get('parent_account_code'))
    w.add('account', b.get('cpa_account_code'))


async def _before_coa(conn: Any, p: dict) -> dict | None:
    code = str(p.get('account_code') or '').strip()
    if p.get('action') not in ('edit', 'delete') or not code:
        return None
    rows = await conn.fetch(
        """SELECT account_code, account_name, account_type, is_detail, account_level,
                  fl_parent_account, fl_cpa_accountcode, is_system
           FROM transaction.account WHERE account_code = $1""",
        code,
    )
    snap = _snapshot(rows[0] if rows else None, {
        'account_code': 'account_code', 'account_name': 'account_name',
        'account_type': 'account_type', 'is_detail': 'is_detail', 'level': 'account_level',
        'parent_account_code': 'fl_parent_account', 'cpa_account_code': 'fl_cpa_accountcode',
        'is_system': 'is_system',
    })
    if snap is not None:
        snap['is_detail'] = snap.get('is_detail') == 'T'
        snap['is_system'] = snap.get('is_system') == 'T'
    return snap
# [COA-KAS] cash_branch / petty_cash — label cabang & GL Interface; before = snapshot rekening saat ini
def _w_cash(p: dict, w: Wants) -> None:
    w.add('branch', p.get('branch_code'))
    w.add('account', p.get('account_interface'))


def _wb_cash(b: dict, w: Wants) -> None:
    w.add('branch', b.get('branch_code'))
    w.add('account', b.get('account_interface'))


def _before_cash(cash_type: str) -> BeforeFn:
    async def before(conn: Any, p: dict) -> dict | None:
        account_no = str(p.get('account_no') or '').strip()
        if p.get('action') not in ('edit', 'delete') or not account_no:
            return None
        rows = await conn.fetch(
            """SELECT fa.accountno, fa.accountname, fa.branchcode, fa.currencycode, fa.balance,
                      fa.status, fa.openingdate, ca.accountinterface, ca.cashcode,
                      ca.username, ca.fundcategory
               FROM transaction.cashaccount ca
               JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
               WHERE ca.accountno = $1 AND ca.cashaccounttype = $2""",
            account_no, cash_type,
        )
        return _snapshot(rows[0] if rows else None, {
            'account_no': 'accountno', 'account_name': 'accountname', 'branch_code': 'branchcode',
            'currency_code': 'currencycode', 'balance': 'balance', 'status': 'status',
            'opening_date': 'openingdate', 'account_interface': 'accountinterface',
            'cash_code': 'cashcode', 'holder_username': 'username', 'fund_category': 'fundcategory',
        })
    return before


def _w_none(p: dict, w: Wants) -> None:
    """Payload hanya berisi ID/ringkasan; label datang dari snapshot `before`."""


def _wb_batch(b: dict, w: Wants) -> None:
    w.add('branch', b.get('branch_code'))


async def _before_hc_batch(conn: Any, p: dict) -> dict | None:
    bid = _int_id(p.get('batch_id'))
    if bid is None:
        return None
    rows = await conn.fetch(
        """SELECT batchid, batchperioddesc, description, uploaddate, uploaduserid,
                  transactiondate, branchcode, grandtotal, totalrecord
           FROM transaction.humancapitalbatch WHERE batchid = $1""",
        bid,
    )
    return _snapshot(rows[0] if rows else None, {
        'batch_id': 'batchid', 'batch_period_desc': 'batchperioddesc', 'description': 'description',
        'upload_date': 'uploaddate', 'upload_user': 'uploaduserid', 'transaction_date': 'transactiondate',
        'branch_code': 'branchcode', 'total_amount': 'grandtotal', 'total_rows': 'totalrecord',
    })


async def _before_multi_bank(conn: Any, p: dict) -> dict | None:
    bid = _int_id(p.get('batch_id'))
    if bid is None:
        return None
    rows = await conn.fetch(
        """SELECT batchid, filename, description, uploaddate, uploaduser, branchcode,
                  totalrecord, totalamount, authstatus
           FROM transaction.batchupload WHERE batchid = $1""",
        bid,
    )
    return _snapshot(rows[0] if rows else None, {
        'batch_id': 'batchid', 'filename': 'filename', 'description': 'description',
        'upload_date': 'uploaddate', 'upload_user': 'uploaduser', 'branch_code': 'branchcode',
        'total_rows': 'totalrecord', 'total_amount': 'totalamount', 'auth_status': 'authstatus',
    })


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
                """SELECT e.employeeid, i.individuname AS employeename
                   FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid
                   WHERE e.employeeid = ANY($1)""",
                sorted(want['employee']),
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

    if want['bank']:
        try:
            for r in await conn.fetch(
                "SELECT bankcode, bankshortname, bankname FROM transaction.bank WHERE bankcode = ANY($1)",
                sorted(want['bank']),
            ):
                put('bank', r['bankcode'], r['bankshortname'] or r['bankname'])
        except Exception as exc:  # noqa: BLE001 — satu namespace gagal tidak menghapus label lain
            logger.warning('display label %s gagal: %s', 'bank', type(exc).__name__)

    if want['budget_owner']:
        try:
            for r in await conn.fetch(
                "SELECT ownerid, ownercode, ownername FROM transaction.budgetowner WHERE ownerid = ANY($1)",
                sorted(int(c) for c in want['budget_owner']),
            ):
                code = (r['ownercode'] or '').strip()
                name = (r['ownername'] or '').strip()
                put('budget_owner', r['ownerid'], f'{code} — {name}' if code and name else (code or name))
        except Exception as exc:  # noqa: BLE001 — satu namespace gagal tidak menghapus label lain
            logger.warning('display label %s gagal: %s', 'budget_owner', type(exc).__name__)

    if want['budget_owner_code']:
        try:
            for r in await conn.fetch(
                "SELECT ownercode, ownername FROM transaction.budgetowner WHERE ownercode = ANY($1)",
                sorted(want['budget_owner_code']),
            ):
                put('budget_owner_code', (r['ownercode'] or '').strip(), r['ownername'])
        except Exception as exc:  # noqa: BLE001 — satu namespace gagal tidak menghapus label lain
            logger.warning('display label %s gagal: %s', 'budget_owner_code', type(exc).__name__)

    if want['budget_period']:
        try:
            for r in await conn.fetch(
                """SELECT periodid, COALESCE(NULLIF(TRIM(periodname), ''), CAST(periodvalue AS VARCHAR)) AS label
                   FROM transaction.budgetperiod WHERE periodid = ANY($1)""",
                sorted(int(c) for c in want['budget_period']),
            ):
                put('budget_period', r['periodid'], r['label'])
        except Exception as exc:  # noqa: BLE001 — satu namespace gagal tidak menghapus label lain
            logger.warning('display label %s gagal: %s', 'budget_period', type(exc).__name__)

    return out


BeforeFn = Callable[[Any, dict], Awaitable["dict | None"]]


def make_resolver(
    extract: Callable[[dict, Wants], None],
    before_fn: BeforeFn | None = None,
    extract_before: Callable[[dict, Wants], None] | None = None,
    branch_scoped: bool = False,
) -> Callable[..., Any]:
    """Resolver label. Dengan `before_fn` → mengembalikan `(labels, before)`.

    Kegagalan baca snapshot tidak menghapus label (before = None)."""
    async def resolver(conn: Any, payload: dict, branch_code: str | None) -> Any:
        w = Wants()
        extract(payload, w)
        w.add('branch', branch_code)
        before = None
        if before_fn is not None:
            try:
                before = await before_fn(conn, payload)
            except Exception as exc:  # noqa: BLE001 — snapshot gagal tidak menggagalkan label
                logger.warning('display before gagal: %s', type(exc).__name__)
            # Objek cabang lain tidak boleh terbaca lewat snapshot (mis. draft berisi account_no cabang lain).
            if (branch_scoped and before and before.get('branch_code')
                    and str(before['branch_code']).strip() != str(branch_code or '').strip()):
                before = None
            if before and extract_before is not None:
                extract_before(before, w)
        labels = await _fetch_labels(conn, w)
        return (labels, before) if before_fn is not None else labels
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


# entity_type → (extractor payload, fungsi snapshot "sebelum", extractor snapshot)
# Snapshot rekening (saldo, kode kas, pemegang) hanya untuk objek di cabang submission (review keamanan 2026-12-18).
BRANCH_SCOPED_BEFORE = frozenset({'bank', 'cash_branch', 'petty_cash'})

_WITH_BEFORE: dict[str, tuple[Callable, BeforeFn | None, Callable | None]] = {
    'budget_owner': (_w_budget_owner, _before_budget_owner, _wb_budget_owner),
    'budget': (_w_budget, None, None),
    'budget_update': (_w_budget, _before_budget, _wb_budget),
    'budget_delete': (_w_budget, _before_budget, _wb_budget),
    'budget_import': (_w_budget_import, None, None),
    'bank': (_w_bank, _before_bank, _wb_bank),
    'coa': (_w_coa, _before_coa, _wb_coa),  # [COA-KAS] coa
    # [COA-KAS]
    'cash_branch': (_w_cash, _before_cash('R'), _wb_cash),
    'petty_cash': (_w_cash, _before_cash('P'), _wb_cash),
    'hc_zis_delete': (_w_none, _before_hc_batch, _wb_batch),
    'hc_zis_update_date': (_w_none, _before_hc_batch, _wb_batch),
    'zis_multi_bank_delete': (_w_none, _before_multi_bank, _wb_batch),
}


def register_defaults(register: Callable[[str, Any], None]) -> None:
    for entity_type, extract in _EXTRACTORS.items():
        register(entity_type, make_resolver(extract))
    for entity_type, (extract, before_fn, extract_before) in _WITH_BEFORE.items():
        scoped = entity_type in BRANCH_SCOPED_BEFORE
        register(entity_type, make_resolver(extract, before_fn, extract_before, branch_scoped=scoped))
