"""Pemetaan GL + resolusi accountinstance untuk posting jurnal — port legacy.

Sumber legacy (`docs/legacy-apps/core/`):
- `script_modules/Transaction.py:667-812` `CreateJournalData` — mesin `parameterjournal`:
  tiap transactionitem punya `parameterjournalid` (kode jurnal, mis. `10`, `15`, `TI`, `C10`, `C20`);
  kaki jurnal = baris `parameterjournalitem` (AccountBase T/P/R, BranchBase, BaseSign, AmountBase).
  AccountBase `T` (accountcode kosong) = `transactionitem.accountcode` — kode GL yang diisi saat item dibuat.
- `script_modules/FinancialAccount.py` — GL per jenis rekening:
  kas/bank `cashaccount.accountinterface` (:105,145,153); penghimpunan `GetCollectionInterface`
  (:186-192, `glinterface PHP_*` per fund_entity); penyaluran `GetDistributionInterface` (:195-239,
  `glinterfaceidentifier`); piutang `GlobalGLInterface` (:387-441).
- `script_modules/accountingapi.py:154-175,3690-3739` — `GetAcountInstance` + `CreateDirectJournalItems`:
  instance `(account_code, branch_code, currency_code)` wajib ada; `fl_account` = kode GL,
  `subaccountcode` = nomor rekening, `nilai_kurs` = 1 (IDR).

Tidak membuat accountinstance otomatis (keputusan Q8): instance hilang → posting ditolak.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Iterable

DEFAULT_CURRENCY = 'IDR'
KODE_KURS_BOOKING = 'BOOKING'
JOURNAL_ITEM_TYPE = 'V'

# (MutationType item, BaseSign kaki) → D/K  (Transaction.py:16-21 MNEMONICS)
MNEMONICS = {('D', 'P'): 'D', ('D', 'N'): 'C', ('C', 'P'): 'C', ('C', 'N'): 'D'}

# FinancialAccount.py:186-192 GetCollectionInterface
COLLECTION_INTERFACE = {1: 'PHP_ZAKAT', 2: 'PHP_INFAQ', 3: 'PHP_WAKAF', 5: 'PHP_NONHALAL'}

# FinancialAccount.py:387-441 — accountreceivabletype → GlobalGLInterface
RECEIVABLE_INTERFACE = {
    'E': 'GLIEMP',          # EmployeeAccountReceivable  (AR.*)
    'D': 'GLIEXTDEB',       # ExternalAccountReceivable  (EXT.AR.*)
    'C': 'GLICASHADV',      # EmployeeCashAdvance        (CA.*)
    'P': 'GLIDISTCASHADV',  # ProgramCashAdvance         (PCA.*)
}


class PostingConfigError(ValueError):
    """Konfigurasi GL / accountinstance tidak lengkap → posting ditolak."""


# ── Struktur data ──────────────────────────────────────────────────────────────

@dataclass
class JournalLine:
    gl_account_code: str
    branch_code: str | None
    debit: Decimal
    credit: Decimal
    currency_code: str = DEFAULT_CURRENCY
    subaccount_no: str | None = None
    subaccount_name: str | None = None
    description: str | None = None
    source_class_id: str | None = None
    source_key_id: int | None = None
    rate: Decimal = Decimal('1')
    additional_description: str | None = None


@dataclass
class ResolvedLine(JournalLine):
    accountinstance_id: int = 0
    nilai_kurs: Decimal = Decimal('1')
    kode_kurs: str = KODE_KURS_BOOKING
    journalitemtype: str = JOURNAL_ITEM_TYPE


@dataclass
class PostingItem:
    """Satu transactionitem yang akan dijurnal lewat mesin `parameterjournal`.

    `account_code` = kode GL item (= `transactionitem.accountcode` legacy).
    Field opsional dipakai AmountBase/AccountBase tertentu (SQL_11/SQL_2/SQL_13 legacy).
    """
    transaction_item_id: int
    journal_code: str
    account_code: str
    branch_code: str
    mutation_type: str
    amount: Decimal
    currency_code: str = DEFAULT_CURRENCY
    rate: Decimal = Decimal('1')
    ref_account_no: str | None = None
    ref_account_name: str | None = None
    description: str | None = None
    source_class_id: str = 'TransactionItem'
    product_id: int | None = None
    percentage_of_amil: Decimal | None = None
    transaction_amount: Decimal | None = None
    extra: dict = field(default_factory=dict)


def _dec(v: Any) -> Decimal:
    if isinstance(v, Decimal):
        return v
    return Decimal(str(v if v is not None else 0))


def _clean(v: Any) -> str:
    return str(v or '').strip()


# ── Resolver GL per jenis rekening ─────────────────────────────────────────────

async def account_info(conn: Any, accountno: str) -> dict:
    """Cabang & nama rekening (`financialaccount`). Legacy `AccountTransactionItem.OnCreate`
    memakai cabang rekening sebagai cabang item (→ cabang kaki jurnal BranchBase 'A')."""
    row = await conn.fetchrow(
        "SELECT branchcode, accountname, currencycode FROM transaction.financialaccount WHERE accountno = $1",
        accountno,
    )
    if not row:
        raise PostingConfigError(f'Rekening {accountno} tidak ditemukan')
    return {
        'branch_code': _clean(row['branchcode']),
        'account_name': row['accountname'],
        'currency_code': _clean(row['currencycode']) or DEFAULT_CURRENCY,
    }


async def gl_for_cash_account(conn: Any, accountno: str) -> str:
    """GL rekening kas/bank/kas kecil/kas cabang = `cashaccount.accountinterface`."""
    gl = await conn.fetchval(
        "SELECT NULLIF(TRIM(accountinterface), '') FROM transaction.cashaccount WHERE accountno = $1",
        accountno,
    )
    if not gl:
        raise PostingConfigError(f'Akun GL (account interface) rekening kas/bank {accountno} belum diset')
    return str(gl).strip()


async def gl_for_product_interface(conn: Any, product_id: int, interface_code: str) -> str:
    """`Product.GetAccountInterface(code).AccountCode` (Product.py:125-138)."""
    row = await conn.fetchrow(
        """
        SELECT NULLIF(TRIM(g.accountcode), '') AS accountcode, p.productcode
        FROM transaction.product p
        LEFT JOIN transaction.glinterface g
          ON g.productid = p.productid AND g.interfacecode = $2
        WHERE p.productid = $1
        ORDER BY g.interfaceid
        LIMIT 1
        """,
        product_id, interface_code,
    )
    if not row or not row['accountcode']:
        product_code = (row['productcode'] if row else None) or product_id
        raise PostingConfigError(f'GL interface {interface_code} pada produk {product_code} tidak ditemukan')
    return str(row['accountcode']).strip()


async def _product_of_account(conn: Any, product_accountno: str) -> dict:
    row = await conn.fetchrow(
        """
        SELECT pa.productid, p.productcode, p.fundcategory, p.programcategory, p.programtype
        FROM transaction.productaccount pa
        JOIN transaction.product p ON p.productid = pa.productid
        WHERE pa.accountno = $1
        """,
        product_accountno,
    )
    if not row:
        raise PostingConfigError(f'Rekening produk {product_accountno} tidak ditemukan')
    return dict(row)


async def gl_for_collection(conn: Any, product_accountno: str, fund_entity: int) -> str:
    """Penghimpunan: `glinterface(productid, PHP_*)` per fund_entity (FinancialAccount.py:186-192)."""
    try:
        code = COLLECTION_INTERFACE[int(fund_entity)]
    except (KeyError, TypeError, ValueError):
        raise PostingConfigError(
            f'Jenis dana {fund_entity} tidak valid untuk penghimpunan rekening {product_accountno}'
        ) from None
    prod = await _product_of_account(conn, product_accountno)
    return await gl_for_product_interface(conn, int(prod['productid']), code)


async def gl_for_distribution(
    conn: Any, fund_product_accountno: str, dist_product_accountno: str, ashnaf: str | None,
) -> str:
    """Penyaluran — port `ProductAccount.GetDistributionInterface(aAshnaf, oDistProduct)`
    (FinancialAccount.py:195-239), dipanggil pada rekening **sumber dana** (`FundAccountNo`)
    dengan produk penyaluran = produk rekening yang disalurkan (Distribution.py:387-389).
    """
    fund = await _product_of_account(conn, fund_product_accountno)
    dist = await _product_of_account(conn, dist_product_accountno)
    fund_category = _clean(fund['fundcategory']).upper()
    if fund_category == 'T':  # infaq tidak terikat → identifier hanya punya 'I'
        fund_category = 'I'
    if fund_category == 'Z':
        row = await conn.fetchrow(
            """
            SELECT interfacecode FROM transaction.glinterfaceidentifier
            WHERE fundcategory = $1 AND ashnaf = $2 AND programcategory = $3
              AND programtype = $4 AND interfacetype = 'D'
            ORDER BY identifier_id LIMIT 1
            """,
            fund_category, _clean(ashnaf), dist['programcategory'], dist['programtype'],
        )
    elif fund_category in ('I', 'W', 'A', 'N'):
        row = await conn.fetchrow(
            """
            SELECT interfacecode FROM transaction.glinterfaceidentifier
            WHERE fundcategory = $1 AND programcategory = $2
              AND programtype = $3 AND interfacetype = 'D'
            ORDER BY identifier_id LIMIT 1
            """,
            fund_category, dist['programcategory'], dist['programtype'],
        )
    else:
        raise PostingConfigError(
            f'Jenis dana produk sumber dana {fund["productcode"]} tidak terdefinisi'
        )
    if not row or not _clean(row['interfacecode']):
        raise PostingConfigError(
            f'Identifier GL penyaluran tidak ditemukan (jenis dana {fund_category}, '
            f'ashnaf {_clean(ashnaf) or "-"}, produk {dist["productcode"]})'
        )
    return await gl_for_product_interface(conn, int(fund['productid']), _clean(row['interfacecode']))


async def gl_for_global_interface(conn: Any, code: str) -> str:
    gl = await conn.fetchval(
        "SELECT NULLIF(TRIM(accountcode), '') FROM transaction.globalglinterface WHERE glinterfacecode = $1",
        code,
    )
    if not gl:
        raise PostingConfigError(f'Global GL interface {code} belum diset')
    return str(gl).strip()


async def gl_for_receivable(conn: Any, accountno: str) -> str:
    """Piutang/uang muka: `GlobalGLInterface` menurut `accountreceivabletype`."""
    ar_type = await conn.fetchval(
        "SELECT accountreceivabletype FROM transaction.accountreceivable WHERE accountno = $1",
        accountno,
    )
    code = RECEIVABLE_INTERFACE.get(_clean(ar_type).upper())
    if not code:
        raise PostingConfigError(f'Jenis rekening piutang {accountno} tidak dikenali')
    return await gl_for_global_interface(conn, code)


async def gl_for_account(conn: Any, accountno: str) -> str:
    """GL rekening kas/bank atau piutang (`FinancialAccount.GetAccountInterface`).

    Rekening produk TIDAK punya GL tunggal (tergantung jenis transaksi) → pakai
    `gl_for_collection` / `gl_for_distribution`.
    """
    row = await conn.fetchrow(
        """
        SELECT
          (SELECT 1 FROM transaction.cashaccount c WHERE c.accountno = $1) AS is_cash,
          (SELECT 1 FROM transaction.accountreceivable r WHERE r.accountno = $1) AS is_ar
        """,
        accountno,
    )
    if row and row['is_cash']:
        return await gl_for_cash_account(conn, accountno)
    if row and row['is_ar']:
        return await gl_for_receivable(conn, accountno)
    raise PostingConfigError(f'Akun GL rekening {accountno} tidak dapat ditentukan')


# ── Mesin parameterjournal (CreateJournalData) ────────────────────────────────

async def load_journal_template(conn: Any, journal_code: str, cache: dict | None = None) -> list[dict]:
    key = _clean(journal_code)
    if cache is not None and key in cache:
        return cache[key]
    rows = await conn.fetch(
        """
        SELECT i.parameterjournalitemid, i.accountbase, i.accountcode, i.branchbase,
               i.basesign, i.currencybase, i.amountbase, i.ratebase, i.description,
               i.issendjournaldescription
        FROM transaction.parameterjournalitem i
        JOIN transaction.parameterjournal p ON p.parameterjournalid = i.parameterjournalid
        WHERE p.journalcode = $1
        ORDER BY i.parameterjournalitemid
        """,
        key,
    )
    tpl = [dict(r) for r in rows]
    if not tpl:
        raise PostingConfigError(f'Parameter jurnal {key} tidak ditemukan')
    if cache is not None:
        cache[key] = tpl
    return tpl


def _amount_base(item: PostingItem, base: str) -> Decimal:
    amount = _dec(item.amount)
    rate = _dec(item.rate)
    b = _clean(base)
    if b in ('Amount', ''):
        return amount
    if b == 'EkuivAmount':
        return amount * rate
    if b in ('AmilAmount', 'PHPAmount', 'EkuivAmilAmount', 'EkuivPHPAmount'):
        if item.percentage_of_amil is None:
            raise PostingConfigError(
                f'Persentase amil wajib untuk parameter jurnal {item.journal_code} ({b})'
            )
        pct = _dec(item.percentage_of_amil)
        part = amount * pct / Decimal(100) if 'Amil' in b else amount * (Decimal(100) - pct) / Decimal(100)
        return part * rate if b.startswith('Ekuiv') else part
    if b == 'RAKAmount':
        if item.transaction_amount is None:
            raise PostingConfigError(f'Nominal transaksi wajib untuk parameter jurnal {item.journal_code}')
        return _dec(item.transaction_amount) - amount
    raise PostingConfigError(f'AmountBase {b} pada parameter jurnal {item.journal_code} belum didukung')


async def build_item_lines(
    conn: Any,
    item: PostingItem,
    *,
    tx_branch_code: str,
    template_cache: dict | None = None,
) -> list[JournalLine]:
    """Kaki jurnal untuk satu item sesuai `parameterjournalitem` (port CreateJournalData)."""
    tpl = await load_journal_template(conn, item.journal_code, template_cache)
    mutation = _clean(item.mutation_type).upper()
    lines: list[JournalLine] = []
    for t in tpl:
        base = _clean(t['accountbase']).upper()
        code = _clean(t['accountcode'])
        if base == 'T':
            if code:
                gl = _clean(item.extra.get(code))
            else:
                gl = _clean(item.account_code)
        elif base == 'P':
            gl = code
        elif base == 'R':
            if not item.product_id:
                raise PostingConfigError(
                    f'Produk wajib untuk parameter jurnal {item.journal_code} (GL interface {code})'
                )
            gl = await gl_for_product_interface(conn, int(item.product_id), code)
        else:
            raise PostingConfigError(
                f'AccountBase {base} pada parameter jurnal {item.journal_code} belum didukung'
            )
        if not gl:
            raise PostingConfigError(
                f'Kode akun detil transaksi tidak valid (item {item.transaction_item_id}, '
                f'AccountBase {base}, kode jurnal {item.journal_code})'
            )

        bb = _clean(t['branchbase']).upper()
        if bb == 'T':
            branch = tx_branch_code
        elif bb == 'M':
            branch = '001'
        else:
            branch = item.branch_code

        cb = _clean(t['currencybase']).upper()
        currency = DEFAULT_CURRENCY if cb == 'I' else (item.currency_code or DEFAULT_CURRENCY)

        try:
            side = MNEMONICS[(mutation, _clean(t['basesign']).upper())]
        except KeyError:
            raise PostingConfigError(
                f'Jenis mutasi {mutation} / tanda {t["basesign"]} tidak valid (kode jurnal {item.journal_code})'
            ) from None
        value = _amount_base(item, t['amountbase'])
        lines.append(JournalLine(
            gl_account_code=gl,
            branch_code=branch,
            debit=value if side == 'D' else Decimal(0),
            credit=value if side == 'C' else Decimal(0),
            currency_code=currency,
            subaccount_no=item.ref_account_no,
            subaccount_name=item.ref_account_name,
            description=item.description,
            source_class_id=item.source_class_id,
            source_key_id=item.transaction_item_id,
            rate=_dec(item.rate),
            additional_description=(
                _clean(t['description']) if _clean(t['issendjournaldescription']).upper() == 'T' else None
            ),
        ))
    return lines


async def build_lines(
    conn: Any, items: Iterable[PostingItem], *, tx_branch_code: str,
) -> list[JournalLine]:
    cache: dict = {}
    out: list[JournalLine] = []
    for it in items:
        out.extend(await build_item_lines(conn, it, tx_branch_code=tx_branch_code, template_cache=cache))
    return out


# ── resolve_lines (GetAcountInstance) ─────────────────────────────────────────

async def resolve_lines(
    conn: Any, lines: list[JournalLine], *, default_branch: str,
) -> list[ResolvedLine]:
    """Validasi akun GL detail + cari accountinstance (batch). Tidak membuat instance."""
    if not lines:
        return []
    norm: list[tuple[JournalLine, str, str, str]] = []
    for ln in lines:
        gl = _clean(ln.gl_account_code)
        branch = _clean(ln.branch_code) or _clean(default_branch)
        cur = (_clean(ln.currency_code) or DEFAULT_CURRENCY).upper()
        if not gl:
            raise PostingConfigError('Kode akun GL kosong pada baris jurnal')
        norm.append((ln, gl, branch, cur))

    codes = sorted({gl for _, gl, _, _ in norm})
    rows = await conn.fetch(
        """
        SELECT account_code FROM transaction.account
        WHERE account_code = ANY(CAST($1 AS TEXT[])) AND is_detail = 'T'
        """,
        codes,
    )
    valid = {_clean(r['account_code']) for r in rows}
    for code in codes:
        if code not in valid:
            raise PostingConfigError(f"Kode akun GL '{code}' tidak valid / bukan akun detail")

    keys = sorted({(gl, br, cur) for _, gl, br, cur in norm})
    inst_rows = await conn.fetch(
        """
        SELECT ai.account_code, ai.branch_code, ai.currency_code, ai.accountinstance_id
        FROM transaction.accountinstance ai
        JOIN unnest(CAST($1 AS TEXT[]), CAST($2 AS TEXT[]), CAST($3 AS TEXT[]))
             AS k(account_code, branch_code, currency_code)
          ON ai.account_code = k.account_code
         AND ai.branch_code = k.branch_code
         AND ai.currency_code = k.currency_code
        ORDER BY ai.accountinstance_id
        """,
        [k[0] for k in keys], [k[1] for k in keys], [k[2] for k in keys],
    )
    inst: dict[tuple[str, str, str], int] = {}
    for r in inst_rows:
        k = (_clean(r['account_code']), _clean(r['branch_code']), _clean(r['currency_code']).upper())
        inst.setdefault(k, int(r['accountinstance_id']))

    out: list[ResolvedLine] = []
    for ln, gl, br, cur in norm:
        iid = inst.get((gl, br, cur))
        if not iid:
            raise PostingConfigError(f'Account instance untuk ({gl}, {br}, {cur}) tidak tersedia')
        out.append(ResolvedLine(
            gl_account_code=gl,
            branch_code=br,
            debit=_dec(ln.debit),
            credit=_dec(ln.credit),
            currency_code=cur,
            subaccount_no=ln.subaccount_no,
            subaccount_name=ln.subaccount_name,
            description=ln.description,
            source_class_id=ln.source_class_id,
            source_key_id=ln.source_key_id,
            rate=_dec(ln.rate),
            additional_description=ln.additional_description,
            accountinstance_id=iid,
            nilai_kurs=Decimal(1) if cur == DEFAULT_CURRENCY else _dec(ln.rate),
        ))
    return out


# Toleransi legacy `Journal.CheckBalance` (accountingapi.py:2679-2706)
BALANCE_TOLERANCE = Decimal('0.05')


def assert_balanced(lines: list[JournalLine]) -> None:
    """Total debit = total kredit, nominal dan ekuivalen (toleransi legacy `CheckBalance`).

    Sengaja total seluruh jurnal, bukan per cabang: jurnal lintas cabang tanpa RAK sah
    (legacy menandainya `journal_state='I'`, lihat `journal_writer.journal_state`).
    """
    debit = credit = debit_eq = credit_eq = Decimal(0)
    for ln in lines:
        rate = _dec(getattr(ln, 'nilai_kurs', None) or ln.rate or 1)
        d, c = _dec(ln.debit), _dec(ln.credit)
        debit += d
        credit += c
        debit_eq += d * rate
        credit_eq += c * rate
    if abs(debit - credit) >= BALANCE_TOLERANCE or abs(debit_eq - credit_eq) >= BALANCE_TOLERANCE:
        raise PostingConfigError(f'Jurnal tidak seimbang (debit {debit} ≠ kredit {credit})')
