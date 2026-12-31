"""Business logic for Uang Muka Pengembalian / LPJ (Cash Advance Return, transactioncode='CAR')."""
from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import AsyncIterator
from zoneinfo import ZoneInfo

from asyncpg import Connection
from fastapi import HTTPException
from pydantic import ValidationError as PydanticValidationError

from app.modules.finance.transaction.fund_distribution.schema import FUND_ENTITY_MAP
from app.shared.accounting import (
    PostingItem, account_info, assert_posting_date_open, build_lines, gl_for_cash_account,
    gl_for_distribution, gl_for_receivable, to_posting_date, write_journal,
)
from app.shared.actor import require_actor
from app.shared.db import fetch_all, fetch_one, get_pool, transaction
from app.shared.errors import safe_error
from app.shared.scope import add_branch_filter
from app.shared.terbilang import terbilang

from .schema import MAX_ITEMS, SETTLEMENT_ASHNAF, SettlementItem


# Legacy `ZakahDistTransactItem` RC_Code per ashnaf (Transaction.py:316-328); 'L' tanpa rc_code.
ASHNAF_RC_CODE = {
    'F': 'ASH001', 'M': 'ASH002', 'H': 'ASH003', 'G': 'ASH004',
    'U': 'ASH005', 'S': 'ASH006', 'I': 'ASH007', 'A': 'ASH008',
}


async def list_pengembalian(
    db: Connection,
    branch_code: str,
    page: int = 1,
    limit: int = 25,
    date_from: str = "",
    date_to: str = "",
    employee_id: str = "",
) -> tuple[list[dict], int]:
    offset = (page - 1) * limit

    where_parts = [
        "t.transactioncode = 'CAR'",
        "ati.accounttitype = 'C'",
        "ati.cattype = 'C'",
        "ar.accountreceivabletype = 'C'",
    ]
    params: list = []
    idx = 1

    if branch_code:
        where_parts.append(f"t.branchcode = ${idx}")
        params.append(branch_code)
        idx += 1
    if date_from:
        where_parts.append(f"CAST(t.actualdate AS DATE) >= ${idx}")
        params.append(date.fromisoformat(date_from))
        idx += 1
    if date_to:
        where_parts.append(f"CAST(t.actualdate AS DATE) <= ${idx}")
        params.append(date.fromisoformat(date_to))
        idx += 1
    if employee_id:
        where_parts.append(f"ar.employeeid = ${idx}")
        params.append(employee_id)
        idx += 1

    where = " AND ".join(where_parts)

    total = await db.fetchval(
        f"""SELECT COUNT(DISTINCT t.transactionid)
            FROM transaction.transaction t
            JOIN transaction.transactionitem ti ON ti.transactionid = t.transactionid
            JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
            JOIN transaction.financialaccount fa ON fa.accountno = ati.accountno
            JOIN transaction.accountreceivable ar ON ar.accountno = ati.accountno
            WHERE {where}""",
        *params,
    )

    params_page = params + [limit, offset]
    rows = await db.fetch(
        f"""SELECT DISTINCT
                t.transactionid AS transaction_id,
                t.transactionno AS transaction_no,
                CAST(t.actualdate AS VARCHAR) AS actual_date,
                t.amount,
                t.authstatus AS auth_status,
                t.branchcode AS branch_code,
                t.inputer,
                t.description,
                t.referenceno AS reference_no,
                fa.accountname AS employee_name,
                ar.employeeid AS employee_id
            FROM transaction.transaction t
            JOIN transaction.transactionitem ti ON ti.transactionid = t.transactionid
            JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
            JOIN transaction.financialaccount fa ON fa.accountno = ati.accountno
            JOIN transaction.accountreceivable ar ON ar.accountno = ati.accountno
            WHERE {where}
            -- SELECT DISTINCT: ORDER BY wajib memakai kolom di select list (#46).
            ORDER BY actual_date DESC, transaction_id DESC
            LIMIT ${idx} OFFSET ${idx + 1}""",
        *params_page,
    )
    return [dict(r) for r in rows], int(total or 0)


# ── Presisi & helper ──────────────────────────────────────────────────────────

_CENT = Decimal('0.01')
ENTITY_TYPE = 'uang_muka_pengembalian'
_HOLD_STATUSES = ('PENDING', 'PROCESSING')
# Kunci payload yang dihitung server — nilai klien tak pernah dipercaya (specs D1).
_SERVER_FIELDS = ('ref_amount', 'total_amount', 'amount', 'fund_entity', 'fund_entity_um')


def _dec(value) -> Decimal:
    return Decimal(str(value)).quantize(_CENT, rounding=ROUND_HALF_UP)


def _money(value, *, label: str = 'Nilai transaksi') -> Decimal:
    """Decimal ≤ 2 desimal dan > 0 (V8)."""
    try:
        raw = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f'{label} tidak valid')
    if not raw.is_finite() or raw <= 0:
        raise ValueError('Nilai transaksi tidak boleh negatif atau 0')
    if raw != raw.quantize(_CENT):
        raise ValueError(f'{label} maksimal 2 desimal')
    return raw.quantize(_CENT)


def _norm_category(value) -> str:
    cat = (value or '').strip().upper()
    return 'I' if cat == 'T' else cat  # infaq tidak terikat ≡ infaq


def _parse_items(raw_items) -> list[SettlementItem]:
    if raw_items is None:
        return []
    if not isinstance(raw_items, list):
        raise ValueError('Rincian item tidak valid')
    if len(raw_items) > MAX_ITEMS:
        raise ValueError(f'Maksimal {MAX_ITEMS} item rincian')
    items: list[SettlementItem] = []
    for n, raw in enumerate(raw_items, 1):
        try:
            items.append(SettlementItem.model_validate(raw))
        except PydanticValidationError as e:
            # Pesan pydantic memuat input mentah → ambil hanya teks aturan kita
            first = e.errors()[0] if e.errors() else {}
            msg = str(first.get('msg', 'tidak valid')).removeprefix('Value error, ')
            raise ValueError(f'Item {n}: {msg}')
    return items


# ── Validasi sumber-tunggal (submit, hold guard, dispatcher) ──────────────────

async def _load_ca_item(conn: Connection, ref_item_id: int, *, for_update: bool) -> dict | None:
    """Item DEBIT uang muka (CA) asal + data karyawan, nominal, cabang. `FOR UPDATE OF ati`
    mengunci penanda LPJ sehingga approve ganda / race tidak double-post."""
    lock = ' FOR UPDATE OF ati' if for_update else ''
    row = await conn.fetchrow(
        f"""SELECT ati.transactionitemid, ati.accountno AS employee_accountno,
                   ati.returntransactionitemid, ati.fundentity,
                   ti.amount AS ref_amount, ti.transactionid AS ca_transactionid,
                   t.transactionno AS ca_transactionno, t.branchcode AS ca_branchcode,
                   t.authstatus AS ca_authstatus, t.transactioncode AS ca_transactioncode,
                   ar.employeeid
            FROM transaction.accounttransactionitem ati
            JOIN transaction.transactionitem ti ON ti.transactionitemid = ati.transactionitemid
            JOIN transaction.transaction t ON t.transactionid = ti.transactionid
            LEFT JOIN transaction.accountreceivable ar
                   ON ar.accountno = ati.accountno AND ar.accountreceivabletype = 'C'
            WHERE ati.transactionitemid = $1
              AND ati.accounttitype = 'C' AND ati.cattype = 'D'{lock}""",
        ref_item_id,
    )
    return dict(row) if row else None


async def _validate(
    conn: Connection,
    payload: dict,
    branch_code: str,
    user_id: str | None = None,
    *,
    for_update: bool = False,
) -> tuple[dict, dict]:
    """Validasi V1–V17 dan hitung ulang semua nilai dari DB.

    Return `(payload_ternormalisasi, ctx)`; `ctx` = baris DB yang dipakai dispatcher.
    `ValueError` (pesan Indonesia) bila tidak valid."""
    branch_code = (branch_code or '').strip()
    if not branch_code:
        raise ValueError('Cabang wajib diisi')

    # V1/V2 — field wajib
    try:
        actual_date = to_posting_date(payload.get('actual_date'))
    except (TypeError, ValueError):
        raise ValueError('Tanggal harus diisi')
    employee_id = str(payload.get('employee_id') or '').strip()
    cash_account_no = str(payload.get('cash_account_no') or '').strip()
    if not employee_id:
        raise ValueError('Karyawan harus dipilih')
    if not cash_account_no:
        raise ValueError('Kas/Bank harus dipilih')
    try:
        ref_item_id = int(payload.get('ref_transaction_item_id') or 0)
    except (TypeError, ValueError):
        ref_item_id = 0
    if ref_item_id <= 0:
        raise ValueError('Uang muka harus dipilih')
    items = _parse_items(payload.get('items'))

    # V3 — item CA ada & terotorisasi
    ca = await _load_ca_item(conn, ref_item_id, for_update=for_update)
    if (not ca or (ca['ca_transactioncode'] or '').strip() != 'CA'
            or (ca['ca_authstatus'] or '').strip() != 'T'):
        raise ValueError('Uang muka tidak ditemukan')
    # V4/V17 — milik karyawan & punya rekening UM
    if not ca['employeeid']:
        raise ValueError('Karyawan Belum Memiliki Rekening Uang Muka')
    if str(ca['employeeid']).strip() != employee_id:
        raise ValueError('Uang muka milik karyawan lain')
    # V5 — cabang sesi (tanpa lintas cabang, walau branch_access='all')
    if (ca['ca_branchcode'] or '').strip() != branch_code:
        raise ValueError('Uang muka bukan milik cabang Anda')
    # V6 — belum di-LPJ
    if ca['returntransactionitemid'] is not None:
        raise ValueError('Uang muka ini sudah memiliki pengembalian (LPJ)')

    # V7 — nominal acuan dari DB
    ref_amount = _dec(ca['ref_amount'])

    # Kas — cabang sesi, aktif, IDR (V5)
    cash = await conn.fetchrow(
        """SELECT ca.accountno, NULLIF(TRIM(ca.cashcode), '') AS cashcode,
                  ca.isamilaccount, ca.productid,
                  -- Kategori dana kas = kategori produk kas (legacy `P.FundCategory`);
                  -- cashaccount.fundcategory hampir selalu NULL di data nyata.
                  COALESCE(NULLIF(TRIM(cp.fundcategory), ''), NULLIF(TRIM(ca.fundcategory), '')) AS fundcategory,
                  fa.branchcode, fa.currencycode, fa.status, fa.accountname
           FROM transaction.cashaccount ca
           JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
           LEFT JOIN transaction.product cp ON cp.productid = ca.productid
           WHERE ca.accountno = $1""",
        cash_account_no,
    )
    if not cash:
        raise ValueError(f'Rekening kas {cash_account_no} tidak ditemukan')
    if (cash['branchcode'] or '').strip() != branch_code:
        raise ValueError('Kas bukan milik cabang Anda')
    if (cash['status'] or '').strip() != 'A':
        raise ValueError('Rekening kas tidak aktif')
    if (cash['currencycode'] or 'IDR').strip() != 'IDR':
        raise ValueError('Rekening kas harus bermata uang IDR')

    # V8–V10 — nominal item, Σ ≤ ref, kas = ref − Σ
    amounts = [_money(it.amount) for it in items]
    total_items = sum(amounts, Decimal('0.00'))
    if total_items > ref_amount:
        raise ValueError('Nilai transaksi melebihi outstanding pemberian')
    cash_amount = ref_amount - total_items

    d_items = [it for it in items if it.item_type == 'D']
    g_items = [it for it in items if it.item_type == 'G']

    fund_account_no: str | None = None
    product_rows: dict[str, dict] = {}
    if d_items:
        # V15 — kas amil + item D ditolak (legacy NameError)
        if (cash['isamilaccount'] or '').strip().upper() == 'T':
            raise ValueError('Kas amil tidak dapat dipakai untuk LPJ dengan item penyaluran')
        # V14 — Sumber Dana
        fund_account_no = str(payload.get('fund_account_no') or '').strip()
        if not fund_account_no:
            raise ValueError('Akun produk Sumber Dana tidak ditemukan')
        cash_cat = _norm_category(cash['fundcategory'])
        fund_ok = await conn.fetchval(
            """SELECT 1
               FROM transaction.productaccount pa
               JOIN transaction.product p ON p.productid = pa.productid
               JOIN transaction.financialaccount fa ON fa.accountno = pa.accountno
               WHERE pa.accountno = $1 AND fa.branchcode = $2 AND fa.currencycode = 'IDR'
                 AND (pa.productid = $3
                      OR NULLIF(TRIM(p.fundcategory), '') IS NULL
                      OR CASE WHEN UPPER(TRIM(p.fundcategory)) = 'T' THEN 'I'
                              ELSE UPPER(TRIM(p.fundcategory)) END = $4)
               LIMIT 1""",
            fund_account_no, branch_code, cash['productid'], cash_cat,
        )
        if not fund_ok:
            raise ValueError('Akun produk Sumber Dana tidak ditemukan')
        # V12 — produk penyaluran
        wanted = sorted({(it.product_account_no or '').strip() for it in d_items})
        rows = await conn.fetch(
            """SELECT pa.accountno, fa.accountname, p.productid, p.productcode, p.fundcategory
               FROM transaction.productaccount pa
               JOIN transaction.product p ON p.productid = pa.productid
               JOIN transaction.financialaccount fa ON fa.accountno = pa.accountno
               WHERE pa.accountno = ANY(CAST($1 AS TEXT[]))
                 AND p.status = 'A' AND fa.branchcode = $2
                 AND ((fa.currencycode = 'IDR' AND p.producttype = 'G') OR p.producttype = 'J')""",
            wanted, branch_code,
        )
        product_rows = {r['accountno']: dict(r) for r in rows}
        for acct in wanted:
            if acct not in product_rows:
                raise ValueError(f'Rekening produk {acct} tidak ditemukan')

    gl_rows: dict[str, str] = {}
    if g_items:
        # V16 — GL detail non-6xxx
        wanted_gl = sorted({(it.gl_code or '').strip() for it in g_items})
        rows = await conn.fetch(
            """SELECT account_code, account_name FROM transaction.account
               WHERE account_code = ANY(CAST($1 AS TEXT[]))
                 AND is_detail = 'T' AND account_code NOT LIKE '6%'""",
            wanted_gl,
        )
        gl_rows = {r['account_code']: (r['account_name'] or '') for r in rows}
        for code in wanted_gl:
            if code not in gl_rows:
                raise ValueError('Kode GL tidak valid')

    # Nama karyawan dari DB (receivedfrom) — bukan dari body
    employee_name = await conn.fetchval(
        """SELECT i.individuname FROM personalia.employee e
           JOIN personalia.individu i ON i.individuid = e.individuid
           WHERE e.employeeid = $1""",
        employee_id,
    )
    if not employee_name:
        employee_name = await conn.fetchval(
            'SELECT accountname FROM transaction.financialaccount WHERE accountno = $1',
            ca['employee_accountno'],
        )
    employee_name = (employee_name or '').strip()

    norm_items: list[dict] = []
    for it, amt in zip(items, amounts):
        if it.item_type == 'D':
            fe = int(it.fund_entity)
            ashnaf = (it.ashnaf or '').strip().upper() if fe == 1 else 'L'
            if ashnaf not in SETTLEMENT_ASHNAF:
                raise ValueError('Ashnaf tidak valid')
            acct = (it.product_account_no or '').strip()
            norm_items.append({
                'item_type': 'D', 'amount': float(amt), 'description': (it.description or '').strip(),
                'product_account_no': acct, 'product_account_name': product_rows[acct]['accountname'],
                'ashnaf': ashnaf, 'fund_entity': fe,
            })
        else:
            code = (it.gl_code or '').strip()
            norm_items.append({
                'item_type': 'G', 'amount': float(amt), 'description': (it.description or '').strip(),
                'gl_code': code, 'gl_name': gl_rows[code],
            })

    paid_to = str(payload.get('paid_to') or '').strip() or (user_id or '').strip().upper()
    normalized = {k: v for k, v in payload.items() if k not in _SERVER_FIELDS}
    normalized.update({
        'actual_date': actual_date.isoformat(),
        'employee_id': employee_id,
        'ref_transaction_no': ca['ca_transactionno'] or '',
        'ref_transaction_item_id': ref_item_id,
        'cash_account_no': cash_account_no,
        'fund_account_no': fund_account_no,
        'reference_no': str(payload.get('reference_no') or '').strip(),
        'description': str(payload.get('description') or '').strip(),
        'paid_to': paid_to[:30],
        'employee_name_db': employee_name,
        'ref_amount': float(ref_amount),
        'total_amount': float(total_items),
        'amount': float(cash_amount),
        'fund_entity_um': int(ca['fundentity'] or 4),
        'items': norm_items,
    })
    ctx = {
        'ca': ca, 'cash': dict(cash), 'actual_date': actual_date,
        'ref_amount': ref_amount, 'total_items': total_items, 'cash_amount': cash_amount,
        'employee_name': employee_name, 'items': items, 'norm_items': norm_items,
        'product_rows': product_rows, 'gl_rows': gl_rows, 'fund_account_no': fund_account_no,
    }
    return normalized, ctx


async def normalize_payload(
    conn: Connection, payload: dict, branch_code: str, user_id: str | None = None,
) -> dict:
    """Validasi + hitung ulang payload dari DB (dipakai router submit). Hanya membaca."""
    normalized, _ = await _validate(conn, payload, branch_code, user_id)
    return normalized


@asynccontextmanager
async def hold_guard(
    payload: dict, branch_code: str, exclude_submission_id: int | None = None,
) -> AsyncIterator[None]:
    """Guard submit `uang_muka_pengembalian` (semua jalur submit): kunci item CA `FOR UPDATE`,
    pra-validasi payload (422), tolak 409 bila ada pengajuan PENDING/PROCESSING lain untuk
    item CA yang sama. Kunci ditahan sampai submission dibuat → pengajuan paralel kedua
    menunggu lalu melihat submission pertama."""
    try:
        ref_item_id = int(payload.get('ref_transaction_item_id') or 0)
    except (TypeError, ValueError):
        ref_item_id = 0
    if ref_item_id <= 0:
        raise HTTPException(422, 'Uang muka harus dipilih')
    async with transaction() as conn:
        try:
            await _validate(conn, payload, branch_code, for_update=True)
        except ValueError as e:
            raise HTTPException(422, safe_error(e))
        params: list = [list(_HOLD_STATUSES), str(ref_item_id)]
        sql = (
            "SELECT s.id FROM otorisasi.submission s "
            f"WHERE s.entity_type = '{ENTITY_TYPE}' "
            "AND s.status = ANY(CAST($1 AS TEXT[])) "
            "AND CAST(s.payload->>'ref_transaction_item_id' AS TEXT) = $2"
        )
        if exclude_submission_id is not None:
            params.append(int(exclude_submission_id))
            sql += f" AND s.id <> ${len(params)}"
        if await conn.fetchval(sql + ' LIMIT 1', *params) is not None:
            raise HTTPException(409, 'Uang muka ini sudah memiliki pengajuan LPJ yang menunggu otorisasi')
        yield


# ── Lookup ────────────────────────────────────────────────────────────────────

def _require_branch(branch_code: str) -> str:
    branch = (branch_code or '').strip()
    if not branch:
        raise ValueError('Cabang wajib diisi')
    return branch


async def lookup_open_cash_advance(employee_id: str, branch_code: str = '') -> list[dict]:
    """UM terbuka karyawan: cabang sesi (wajib), authorized, belum LPJ, tanpa pengajuan tertunda."""
    branch = _require_branch(branch_code)
    rows = await fetch_all(
        f"""SELECT
                t.transactionid,
                t.transactionno AS transaction_no,
                CAST(t.actualdate AS VARCHAR) AS actual_date,
                t.description,
                ti.amount,
                ti.transactionitemid
            FROM transaction.transaction t
            JOIN transaction.transactionitem ti ON ti.transactionid = t.transactionid
            JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
            JOIN transaction.accountreceivable ar ON ar.accountno = ati.accountno
            WHERE t.transactioncode = 'CA'
              AND t.authstatus = 'T'
              AND ati.accounttitype = 'C'
              AND ati.cattype = 'D'
              AND ar.accountreceivabletype = 'C'
              AND ar.employeeid = $1
              AND t.branchcode = $2
              AND ati.returntransactionitemid IS NULL
              AND NOT EXISTS (
                SELECT 1 FROM otorisasi.submission s
                WHERE s.entity_type = '{ENTITY_TYPE}'
                  AND s.status = ANY(CAST($3 AS TEXT[]))
                  AND CAST(s.payload->>'ref_transaction_item_id' AS TEXT) = CAST(ti.transactionitemid AS VARCHAR)
              )
            ORDER BY t.actualdate DESC
            LIMIT 50""",
        employee_id, branch, list(_HOLD_STATUSES),
    )
    return rows


def _search_clause(search: str, columns: tuple[str, ...], params: list) -> str:
    """Pencarian substring case-insensitive tanpa wildcard LIKE (aman dari `%`/`_`)."""
    term = (search or '').strip()
    if not term:
        return ''
    params.append(term)
    n = len(params)
    return ' AND (' + ' OR '.join(f"POSITION(LOWER(${n}) IN LOWER(COALESCE({c}, ''))) > 0" for c in columns) + ')'


async def lookup_cash_account(branch_code: str, search: str = '') -> list[dict]:
    branch = _require_branch(branch_code)
    params: list = [branch]
    search_sql = _search_clause(search, ('ca.accountno', 'fa.accountname'), params)
    rows = await fetch_all(
        f"""SELECT ca.accountno AS cash_account_no,
                   fa.accountname AS cash_account_name,
                   COALESCE(NULLIF(TRIM(cp.fundcategory), ''), NULLIF(TRIM(ca.fundcategory), '')) AS fund_category,
                   COALESCE(UPPER(TRIM(ca.isamilaccount)) = 'T', FALSE) AS is_amil_account,
                   fp.accountno AS fund_account_no,
                   fp.accountname AS fund_account_name
            FROM transaction.cashaccount ca
            JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
            LEFT JOIN transaction.product cp ON cp.productid = ca.productid
            LEFT JOIN LATERAL (
                SELECT pa.accountno, pfa.accountname
                FROM transaction.productaccount pa
                JOIN transaction.financialaccount pfa ON pfa.accountno = pa.accountno
                WHERE pa.productid = ca.productid
                  AND pfa.branchcode = $1 AND pfa.currencycode = 'IDR'
                ORDER BY pa.accountno LIMIT 1
            ) fp ON TRUE
            WHERE fa.status = 'A' AND fa.branchcode = $1 AND fa.currencycode = 'IDR'{search_sql}
            ORDER BY fa.accountname
            LIMIT 100""",
        *params,
    )
    return rows


async def lookup_fund_product_account(branch_code: str, cash_account_no: str) -> list[dict]:
    """Sumber Dana (legacy `lookupFundProductAccount`). Kategori diturunkan dari kas di server."""
    branch = _require_branch(branch_code)
    cash = await fetch_one(
        """SELECT COALESCE(NULLIF(TRIM(cp.fundcategory), ''), NULLIF(TRIM(ca.fundcategory), '')) AS fundcategory, ca.productid
           FROM transaction.cashaccount ca
           JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
           LEFT JOIN transaction.product cp ON cp.productid = ca.productid
           WHERE ca.accountno = $1 AND fa.branchcode = $2""",
        (cash_account_no or '').strip(), branch,
    )
    if not cash:
        return []
    return await fetch_all(
        """SELECT pa.accountno AS account_no, fa.accountname AS account_name,
                  p.productcode AS product_code,
                  NULLIF(TRIM(p.fundcategory), '') AS fund_category
           FROM transaction.productaccount pa
           JOIN transaction.product p ON p.productid = pa.productid
           JOIN transaction.financialaccount fa ON fa.accountno = pa.accountno
           WHERE p.status = 'A' AND fa.branchcode = $1 AND fa.currencycode = 'IDR'
             AND (pa.productid = $3  -- sumber dana bawaan kas selalu ditawarkan (auto-isi legacy)
                  OR (p.producttype IN ('C', 'Z')
                      AND (NULLIF(TRIM(p.fundcategory), '') IS NULL
                           OR CASE WHEN UPPER(TRIM(p.fundcategory)) = 'T' THEN 'I'
                                   ELSE UPPER(TRIM(p.fundcategory)) END = $2)))
           ORDER BY fa.accountname
           LIMIT 100""",
        branch, _norm_category(cash['fundcategory']), cash['productid'],
    )


async def lookup_dist_product(branch_code: str, search: str = '') -> list[dict]:
    """Produk item D (legacy `VProduct`)."""
    branch = _require_branch(branch_code)
    params: list = [branch]
    search_sql = _search_clause(search, ('pa.accountno', 'fa.accountname', 'p.productcode'), params)
    rows = await fetch_all(
        f"""SELECT pa.accountno AS account_no, fa.accountname AS account_name,
                   p.productid AS product_id, p.productcode AS product_code,
                   NULLIF(TRIM(p.fundcategory), '') AS fund_category
            FROM transaction.productaccount pa
            JOIN transaction.product p ON p.productid = pa.productid
            JOIN transaction.financialaccount fa ON fa.accountno = pa.accountno
            WHERE p.status = 'A' AND fa.branchcode = $1
              AND ((fa.currencycode = 'IDR' AND p.producttype = 'G') OR p.producttype = 'J'){search_sql}
            ORDER BY fa.accountname
            LIMIT 100""",
        *params,
    )
    for r in rows:
        r['suggested_fund_entity'] = FUND_ENTITY_MAP.get((r['fund_category'] or '').upper())
    return rows


async def lookup_gl_account(search: str = '') -> list[dict]:
    """Kode GL item G: akun detail non-6xxx (legacy `Account`)."""
    params: list = []
    search_sql = _search_clause(search, ('c.account_code', 'c.account_name'), params)
    return await fetch_all(
        f"""SELECT c.account_code, COALESCE(c.account_name, '') AS account_name
            FROM transaction.account c
            WHERE c.is_detail = 'T' AND c.account_code NOT LIKE '6%'{search_sql}
            ORDER BY c.account_code
            LIMIT 100""",
        *params,
    )


# ── Dispatcher ────────────────────────────────────────────────────────────────

async def create_from_payload(payload: dict, user_id: str, branch_code: str) -> int:
    """Otorisasi dispatcher — membuat transaksi CAR setelah supervisor approve.

    Semua nilai dihitung ulang dari DB di dalam satu `conn.transaction()` (kunci item CA
    `FOR UPDATE` → tak ada double-post). Return transactionid sebagai result_entity_id."""
    user = require_actor(user_id, 'user_id').upper()
    branch_code = require_actor(branch_code, 'branch_code')
    pool = get_pool()
    reference_no = str(payload.get('reference_no') or '')
    description = str(payload.get('description') or '')

    now = datetime.now(timezone.utc)
    now_naive = now.replace(tzinfo=None)

    async with pool.acquire() as conn:
        async with conn.transaction():
            norm, ctx = await _validate(conn, payload, branch_code, user, for_update=True)
            actual_date: date = ctx['actual_date']
            year = actual_date.year
            # Cek periode akuntansi + kunci posting (shared) SEBELUM menulis apa pun
            period = await assert_posting_date_open(conn, actual_date)

            ca = ctx['ca']
            cash = ctx['cash']
            ref_item_id = int(ca['transactionitemid'])
            ref_amount: Decimal = ctx['ref_amount']
            cash_amount: Decimal = ctx['cash_amount']
            total_items: Decimal = ctx['total_items']
            employee_accountno = ca['employee_accountno']
            ca_transaction_id = int(ca['ca_transactionid'])
            ca_transactionno = ca['ca_transactionno'] or ''
            fund_entity_um = int(ca['fundentity'] or 4)
            cash_financial_accountno = cash['accountno']
            cash_code = cash['cashcode'] or 'LAZ'
            fund_account_no = ctx['fund_account_no']
            norm_items = ctx['norm_items']

            # Kunci saldo rekening dalam urutan tetap (hindari deadlock antar-approve)
            lock_accts = sorted({employee_accountno, cash_financial_accountno}
                                | {i['product_account_no'] for i in norm_items if i['item_type'] == 'D'})
            await conn.fetch(
                """SELECT accountno FROM transaction.financialaccount
                   WHERE accountno = ANY(CAST($1 AS TEXT[])) ORDER BY accountno FOR UPDATE""",
                lock_accts,
            )

            # GL: uang muka = GlobalGLInterface GLICASHADV; kas = cashaccount.accountinterface
            employee_gl = await gl_for_receivable(conn, employee_accountno)
            emp_info = await account_info(conn, employee_accountno)
            emp_branch = emp_info['branch_code'] or branch_code
            cash_gl = cash_info = cash_branch = None
            if cash_amount > 0:
                cash_gl = await gl_for_cash_account(conn, cash_financial_accountno)
                cash_info = await account_info(conn, cash_financial_accountno)
                cash_branch = cash_info['branch_code'] or branch_code

            seq = await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')")
            transaction_no = f"KK-{year}-{branch_code}-{cash_code}-{int(seq):07d}"
            jseq = await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')")
            journal_no = f"CAR.{year}.{actual_date.month:02d}.{int(jseq):07d}"

            desc = (description or f"Pengembalian {ca_transactionno}")[:100]
            journal_code = '10'
            paid_to = (norm['paid_to'] or user)[:30]
            received_from = (ctx['employee_name'] or '')[:30]

            # transaction.amount = ref_amount (nilai UM penuh, parity legacy), bukan nominal kas
            transaction_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transaction')"))
            await conn.execute(
                """INSERT INTO transaction.transaction
                   (transactionid, transactiondate, transactiontime, actualdate,
                    referenceno, description, inputer, transactioncode, channelcode,
                    branchcode, authstatus, isposted, journalno, amount, currencycode,
                    transactionno, paidto, receivedfrom)
                   VALUES ($1,$2,$3,$4,$5,$6,$7,'CAR','10',$8,'T','F',$9,$10,'IDR',$11,$12,$13)""",
                transaction_id, now_naive, now_naive, actual_date,
                reference_no[:30], desc, user,
                branch_code, journal_no, ref_amount, transaction_no, paid_to, received_from,
            )

            block_id = int(await conn.fetchval("SELECT nextval('transaction.seq_journalblock')"))
            await conn.execute(
                """INSERT INTO transaction.journalblock
                   (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
                   VALUES ($1,'Transaction',$2,$3,'CORE','CAR')""",
                block_id, transaction_id, journal_no,
            )

            posting_items: list[PostingItem] = []
            item_sql = (
                """INSERT INTO transaction.transactionitem
                   (transactionitemid, transactionid, branchcode, currencycode,
                    mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
                    description, refaccountno, refaccountname, accountcode, parameterjournalid)
                   VALUES ($1,$2,$3,'IDR',$4,$5,1.0,$6,$7,$8,$9,$10,$11,$12)"""
            )

            # 1. Kredit UM = ref_amount (DB), fundentity dari item CA asal
            car_item_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionitem')"))
            await conn.execute(
                item_sql, car_item_id, transaction_id, emp_branch, 'C', ref_amount, float(ref_amount),
                'A', desc, employee_accountno, emp_info['account_name'], employee_gl, journal_code,
            )
            await conn.execute(
                """INSERT INTO transaction.accounttransactionitem
                   (transactionitemid, accounttitype, accountno, cattype, fundentity, isupdatebalance)
                   VALUES ($1,'C',$2,'C',$3,'T')""",
                car_item_id, employee_accountno, fund_entity_um,
            )
            await conn.execute(
                "UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) - $2 WHERE accountno = $1",
                employee_accountno, float(ref_amount),
            )
            posting_items.append(PostingItem(
                transaction_item_id=car_item_id, journal_code=journal_code, account_code=employee_gl,
                branch_code=emp_branch, mutation_type='C', amount=ref_amount,
                ref_account_no=employee_accountno, ref_account_name=emp_info['account_name'],
                description=desc, source_class_id='CAReturnTransactItem',
            ))

            # 2. Debit kas — hanya bila cash_amount > 0
            cash_item_id: int | None = None
            if cash_amount > 0:
                cash_item_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionitem')"))
                await conn.execute(
                    item_sql, cash_item_id, transaction_id, cash_branch, 'D', cash_amount, float(cash_amount),
                    'A', desc, cash_financial_accountno, cash_info['account_name'], cash_gl, journal_code,
                )
                await conn.execute(
                    """INSERT INTO transaction.accounttransactionitem
                       (transactionitemid, accountno, isupdatebalance) VALUES ($1,$2,'T')""",
                    cash_item_id, cash_financial_accountno,
                )
                await conn.execute(
                    "UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $2 WHERE accountno = $1",
                    cash_financial_accountno, float(cash_amount),
                )
                posting_items.append(PostingItem(
                    transaction_item_id=cash_item_id, journal_code=journal_code, account_code=cash_gl,
                    branch_code=cash_branch, mutation_type='D', amount=cash_amount,
                    ref_account_no=cash_financial_accountno, ref_account_name=cash_info['account_name'],
                    description=desc, source_class_id='AccountTransactionItem',
                ))

            # 3. Item D (penyaluran) & G (amil/GL)
            for it in norm_items:
                amt = _dec(it['amount'])
                item_desc = (it['description'] or desc)[:100]
                item_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionitem')"))
                if it['item_type'] == 'D':
                    acct = it['product_account_no']
                    item_gl = await gl_for_distribution(conn, fund_account_no, acct, it['ashnaf'])
                    info = await account_info(conn, acct)
                    item_branch = info['branch_code'] or branch_code
                    await conn.execute(
                        item_sql, item_id, transaction_id, item_branch, 'D', amt, float(amt),
                        'A', item_desc, acct, info['account_name'], item_gl, journal_code,
                    )
                    rc_code = ASHNAF_RC_CODE.get(it['ashnaf'])
                    if rc_code:
                        await conn.execute(
                            "UPDATE transaction.transactionitem SET rc_code = $2 WHERE transactionitemid = $1",
                            item_id, rc_code,
                        )
                    await conn.execute(
                        """INSERT INTO transaction.accounttransactionitem
                           (transactionitemid, accounttitype, accountno, ashnaf, fundentity,
                            fundaccountno, isupdatebalance)
                           VALUES ($1,'Z',$2,$3,$4,$5,'T')""",
                        item_id, acct, it['ashnaf'], it['fund_entity'], fund_account_no,
                    )
                    await conn.execute(
                        "UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) - $2 WHERE accountno = $1",
                        acct, float(amt),
                    )
                    posting_items.append(PostingItem(
                        transaction_item_id=item_id, journal_code=journal_code, account_code=item_gl,
                        branch_code=item_branch, mutation_type='D', amount=amt,
                        ref_account_no=acct, ref_account_name=info['account_name'],
                        description=item_desc, source_class_id='ZakahDistTransactItem',
                    ))
                else:
                    code, name = it['gl_code'], (it['gl_name'] or '')[:100]
                    # Type 'G': glnumber = accountcode = refaccountno = kode GL; tanpa ati/saldo
                    await conn.execute(
                        """INSERT INTO transaction.transactionitem
                           (transactionitemid, transactionid, branchcode, currencycode,
                            mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
                            description, refaccountno, refaccountname, accountcode, parameterjournalid,
                            glnumber)
                           VALUES ($1,$2,$3,'IDR','D',$4,1.0,$5,'G',$6,$7,$8,$7,$9,$7)""",
                        item_id, transaction_id, branch_code, amt, float(amt),
                        item_desc, code, name, journal_code,
                    )
                    posting_items.append(PostingItem(
                        transaction_item_id=item_id, journal_code=journal_code, account_code=code,
                        branch_code=branch_code, mutation_type='D', amount=amt,
                        ref_account_no=code, ref_account_name=name,
                        description=item_desc, source_class_id='GLTransactionItem',
                    ))

            # 4. Budget return — hanya item kas; nilai = nominal kas (parity CreateBudgetTransactionReturn)
            if cash_item_id is not None:
                budget_id = await conn.fetchval(
                    "SELECT budgetid FROM transaction.budgettransaction WHERE transactionitemid = $1",
                    ref_item_id,
                )
                if budget_id and int(budget_id) > 0:
                    await conn.fetchval(
                        "SELECT budgetid FROM transaction.budget WHERE budgetid = $1 FOR UPDATE", int(budget_id),
                    )
                    await conn.execute(
                        """INSERT INTO transaction.budgettransaction
                           (transactionitemid, budgetid, budgettranstype)
                           VALUES ($1,$2,'R')""",
                        cash_item_id, int(budget_id),
                    )
                    await conn.execute(
                        "UPDATE transaction.budget SET realization = COALESCE(realization, 0) - $2 WHERE budgetid = $1",
                        int(budget_id), float(cash_amount),
                    )

            # 5. Jurnal (Σ Dr = Cr UM; assert_balanced di dalam build_lines/write_journal)
            lines = await build_lines(conn, posting_items, tx_branch_code=branch_code)
            await write_journal(
                conn, journal_no=journal_no, journal_type='CAR', tx_date=actual_date,
                period=period, description=desc, userid=user,
                branch_code=branch_code, source_app_ref=str(transaction_id),
                block_id=block_id, lines=lines, now=now_naive,
            )

            # 6. Tandai item CA asal sudah di-LPJ (atomik; 0 baris = sudah diambil proses lain)
            marked = await conn.execute(
                """UPDATE transaction.accounttransactionitem SET returntransactionitemid = $2
                   WHERE transactionitemid = $1 AND returntransactionitemid IS NULL""",
                ref_item_id, car_item_id,
            )
            if marked != 'UPDATE 1':
                raise ValueError('Uang muka ini sudah memiliki pengembalian (LPJ)')

            await conn.execute(
                """INSERT INTO transaction.cashadvancereturninfo
                   (sourcetransactionid, returntransactionid, branchcode, returnamount, reimburseamount)
                   VALUES ($1,$2,$3,$4,0)""",
                ca_transaction_id, transaction_id, branch_code, float(cash_amount),
            )

            hist_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transhistoryofchanges')"))
            await conn.execute(
                """INSERT INTO transaction.transhistoryofchanges
                   (historyid, transactionid, transactionno, userid, processtime, changetype)
                   VALUES ($1,$2,$3,$4,$5,'I')""",
                hist_id, transaction_id, transaction_no, user, now_naive,
            )

    return transaction_id


# ── Detail & kwitansi (Fase B) ────────────────────────────────────────────────

async def get_detail(transaction_id: int, scope_branch: str | None = None) -> dict | None:
    """Detail LPJ (`transactioncode='CAR'`). Di luar scope cabang → None (404)."""
    sql, params = add_branch_filter(
        """SELECT t.transactionid, t.transactionno AS transaction_no,
                  CAST(CAST(t.actualdate AS DATE) AS VARCHAR) AS actual_date, t.amount,
                  t.authstatus AS auth_status, t.branchcode AS branch_code, t.inputer,
                  t.description, t.referenceno AS reference_no, t.paidto AS paid_to,
                  t.receivedfrom AS received_from
           FROM transaction.transaction t
           WHERE t.transactionid = $1 AND t.transactioncode = 'CAR'""",
        [transaction_id], 't.branchcode', scope_branch,
    )
    head = await fetch_one(sql, *params)
    if not head:
        return None

    info = await fetch_one(
        """SELECT i.returnamount, st.transactionno AS ref_transaction_no
           FROM transaction.cashadvancereturninfo i
           JOIN transaction.transaction st ON st.transactionid = i.sourcetransactionid
           WHERE i.returntransactionid = $1""",
        transaction_id,
    )
    rows = await fetch_all(
        """SELECT ti.transactionitemid, ti.transactionitemtype AS item_type_raw, ti.mutationtype,
                  ti.amount, ti.description, ti.refaccountno AS account_no,
                  ti.refaccountname AS account_name,
                  ati.accounttitype, ati.cattype, ati.ashnaf, ati.fundentity, ati.accountno AS ati_accountno
           FROM transaction.transactionitem ti
           LEFT JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
           WHERE ti.transactionid = $1
           ORDER BY ti.transactionitemid""",
        transaction_id,
    )
    items: list[dict] = []
    employee_name = None
    for r in rows:
        if r['accounttitype'] == 'C' and r['cattype'] == 'C':
            kind = 'UM'
            employee_name = r['account_name']
        elif r['accounttitype'] == 'Z':
            kind = 'D'
        elif r['item_type_raw'] == 'G':
            kind = 'G'
        else:
            kind = 'CASH'
        items.append({
            'item_type': kind, 'account_no': r['account_no'], 'account_name': r['account_name'],
            'description': r['description'], 'amount': float(r['amount'] or 0),
            'ashnaf': r['ashnaf'] if kind == 'D' else None,
            'fund_entity': r['fundentity'] if kind == 'D' else None,
        })
    head['amount'] = float(head['amount'] or 0)
    head['ref_transaction_no'] = (info or {}).get('ref_transaction_no')
    head['cash_amount'] = float((info or {}).get('returnamount') or 0)
    head['employee_name'] = employee_name
    head['items'] = items
    return head


async def get_receipt(
    transaction_id: int, scope_branch: str | None = None, printed_by: str | None = None,
) -> dict | None:
    """Data kwitansi (JSON; FE `window.print`). Hanya transaksi authorized; selainnya → None (404).

    Parity `Voucher.GetKwitansiVoucherKredit`: total = `transaction.amount` (= nilai UM)."""
    detail = await get_detail(transaction_id, scope_branch=scope_branch)
    if not detail or detail['auth_status'] != 'T':
        return None
    org = await fetch_one(
        "SELECT nilai_parameter_string AS v FROM transaction.parameterglobal WHERE kode_parameter = 'COMPNAME'"
    )
    total = float(detail['amount'])
    lines = [
        {
            'line': n,
            'account_code': i['account_no'],
            'account_name': i['account_name'],
            'description': i['description'],
            'amount': i['amount'],
        }
        for n, i in enumerate((i for i in detail['items'] if i['item_type'] in ('D', 'G')), 1)
    ]
    now = datetime.now(ZoneInfo('Asia/Jakarta'))
    return {
        'transaction_no': detail['transaction_no'],
        'received_from': detail['received_from'] or detail['employee_name'],
        'paid_to': detail['paid_to'],
        'ref_transaction_no': detail['ref_transaction_no'],
        'amount': total,
        'amount_in_words': terbilang(total),
        'organization_name': ((org or {}).get('v') or '').strip(),
        'printed_by': (printed_by or '').strip().upper() or None,
        'printed_at': now.isoformat(timespec='seconds'),
        'paid_date': detail['actual_date'],
        'description': detail['description'],
        'currency_symbol': 'Rp',
        'lines': lines,
        'cash_amount': detail['cash_amount'],
        'total': total,
    }
