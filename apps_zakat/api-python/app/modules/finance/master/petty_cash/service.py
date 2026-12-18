from __future__ import annotations

from app.modules.finance.master import cash_authz
from app.modules.finance.master.petty_cash.schema import (
    BranchLookupItem,
    CurrencyLookupItem,
    GlAccountLookupItem,
    HolderLookupItem,
    PettyCashDetail,
    PettyCashList,
    PettyCashRow,
    Pagination,
)
from app.shared.db import fetch_all, fetch_one
from app.shared.scope import add_branch_filter


# ── Helpers ───────────────────────────────────────────────────────────────────

def _to_row(r: dict) -> PettyCashRow:
    return PettyCashRow(
        account_no=r["accountno"] or "",
        account_name=r["accountname"],
        cash_code=r["cashcode"],
        branch_code=r["branchcode"],
        currency_code=r["currencycode"],
        balance=float(r["balance"]) if r["balance"] is not None else None,
        status=r["status"],
        holder_username=r.get("username"),
        fund_category=r.get("fundcategory"),
    )


# ── List ──────────────────────────────────────────────────────────────────────
# Generik per `cash_type` ('P' Kas Kecil, 'R' Kas Besar) — discriminator konstanta dari kode.

def _build_where(search: str | None, cash_type: str) -> tuple[str, list]:
    params: list = [cash_type]
    conds: list[str] = ["ca.cashaccounttype = $1"]

    if search and search.strip():
        params.append(f"%{search.strip().lower()}%")
        p = len(params)
        conds.append(
            f"(LOWER(COALESCE(fa.accountno, '')) LIKE ${p}"
            f" OR LOWER(COALESCE(fa.accountname, '')) LIKE ${p}"
            f" OR LOWER(COALESCE(ca.cashcode, '')) LIKE ${p}"
            f" OR LOWER(COALESCE(ca.username, '')) LIKE ${p})"
        )

    return "WHERE " + " AND ".join(conds), params


async def list_cash_accounts(
    cash_type: str,
    search: str | None = None,
    page: int = 1,
    page_size: int = 25,
    scope_branch: str | None = None,
) -> PettyCashList:
    page = max(1, page)
    page_size = max(1, min(500, page_size))
    where, params = _build_where(search, cash_type)
    where, params = add_branch_filter(where, params, "fa.branchcode", scope_branch)

    total_row = await fetch_one(
        f"""
        SELECT CAST(COUNT(*) AS INTEGER) AS c
        FROM transaction.financialaccount fa
        JOIN transaction.cashaccount ca ON ca.accountno = fa.accountno
        {where}
        """,
        *params,
    )
    total_count = int((total_row or {}).get("c", 0))

    limit_pos = len(params) + 1
    offset_pos = len(params) + 2
    page_rows = await fetch_all(
        f"""
        SELECT
            fa.accountno,
            fa.accountname,
            ca.cashcode,
            ca.username,
            ca.fundcategory,
            fa.branchcode,
            fa.currencycode,
            fa.balance,
            fa.status
        FROM transaction.financialaccount fa
        JOIN transaction.cashaccount ca ON ca.accountno = fa.accountno
        {where}
        ORDER BY fa.accountno
        LIMIT ${limit_pos} OFFSET ${offset_pos}
        """,
        *(params + [page_size, (page - 1) * page_size]),
    )

    total_pages = (total_count + page_size - 1) // page_size if total_count else 0

    return PettyCashList(
        rows=[_to_row(r) for r in page_rows],
        pagination=Pagination(
            page=page,
            page_size=page_size,
            total=total_count,
            total_pages=total_pages,
        ),
    )


async def list_petty_cash(
    search: str | None = None,
    page: int = 1,
    page_size: int = 25,
    scope_branch: str | None = None,
) -> PettyCashList:
    return await list_cash_accounts("P", search, page, page_size, scope_branch)


# ── Detail ────────────────────────────────────────────────────────────────────

async def get_cash_account_detail(
    cash_type: str, account_no: str, scope_branch: str | None = None
) -> PettyCashDetail | None:
    """Detail rekening; `scope_branch` terisi → rekening cabang lain = None."""
    sql, params = add_branch_filter(
        """
        SELECT
            fa.accountno,
            fa.accountname,
            ca.cashcode,
            ca.accountinterface,
            ca.username,
            ca.fundcategory,
            fa.currencycode,
            fa.branchcode,
            fa.balance,
            fa.status,
            fa.openingdate
        FROM transaction.financialaccount fa
        JOIN transaction.cashaccount ca ON ca.accountno = fa.accountno
        WHERE fa.accountno = $1 AND ca.cashaccounttype = $2
        """,
        [account_no, cash_type],
        "fa.branchcode",
        scope_branch,
    )
    row = await fetch_one(sql, *params)
    if not row:
        return None

    opening_date: str | None = None
    if row["openingdate"] is not None:
        try:
            opening_date = row["openingdate"].strftime("%Y-%m-%d")
        except AttributeError:
            opening_date = str(row["openingdate"])[:10]

    return PettyCashDetail(
        account_no=row["accountno"] or "",
        account_name=row["accountname"],
        cash_code=row["cashcode"],
        account_interface=row["accountinterface"],
        currency_code=row["currencycode"],
        branch_code=row["branchcode"],
        balance=float(row["balance"]) if row["balance"] is not None else None,
        status=row["status"],
        opening_date=opening_date,
        holder_username=row["username"],
        fund_category=row["fundcategory"],
    )


async def get_petty_cash_detail(
    account_no: str, scope_branch: str | None = None
) -> PettyCashDetail | None:
    return await get_cash_account_detail("P", account_no, scope_branch)


# ── Otorisasi (maker-checker) ─────────────────────────────────────────────────
# [COA-KAS] Tulis Kas Kecil HANYA lewat save-and-submit (entity `petty_cash`); logika bersama di cash_authz.

async def create_from_payload(payload: dict, user_id: str, branch_code: str):
    """Dispatcher `petty_cash` (create/edit/delete, cashaccounttype='P')."""
    await cash_authz.dispatch(cash_authz.ENTITY_PETTY_CASH, payload, user_id, branch_code)
    return None  # result_entity_id integer; Kas Kecil memakai accountno (varchar)


def submit_guard(payload: dict, branch_code: str, exclude_submission_id: int | None = None):
    return cash_authz.submit_guard(cash_authz.ENTITY_PETTY_CASH, payload, branch_code, exclude_submission_id)


# ── Lookups ───────────────────────────────────────────────────────────────────

async def get_lookup_branches() -> list[BranchLookupItem]:
    rows = await fetch_all(
        "SELECT branchcode, branchname FROM transaction.branch WHERE isactive = 'T' ORDER BY branchcode"
    )
    return [
        BranchLookupItem(branch_code=r["branchcode"], branch_name=r["branchname"])
        for r in rows
    ]


async def get_lookup_currencies() -> list[CurrencyLookupItem]:
    rows = await fetch_all(
        "SELECT currency_code, short_name, full_name FROM transaction.currency ORDER BY currency_code"
    )
    return [
        CurrencyLookupItem(
            currency_code=r["currency_code"],
            short_name=r["short_name"],
            full_name=r["full_name"],
        )
        for r in rows
    ]


async def get_lookup_gl_accounts(search: str | None = None) -> list[GlAccountLookupItem]:
    if search and search.strip():
        p = f"%{search.strip().lower()}%"
        rows = await fetch_all(
            """
            SELECT account_code, account_name FROM transaction.account
            WHERE is_detail = 'T'
              AND (LOWER(COALESCE(account_code, '')) LIKE $1
                   OR LOWER(COALESCE(account_name, '')) LIKE $1)
            ORDER BY account_code LIMIT 50
            """,
            p,
        )
    else:
        rows = await fetch_all(
            """
            SELECT account_code, account_name FROM transaction.account
            WHERE is_detail = 'T'
            ORDER BY account_code LIMIT 50
            """
        )
    return [
        GlAccountLookupItem(account_code=r["account_code"], account_name=r["account_name"])
        for r in rows
    ]


async def get_lookup_holders(search: str | None = None) -> list[HolderLookupItem]:
    """Pemegang Kas Kecil = user aplikasi (`enterprise.userapp`, id_user)."""
    if search and search.strip():
        p = f"%{search.strip().lower()}%"
        rows = await fetch_all(
            """
            SELECT id_user, nama_user FROM enterprise.userapp
            WHERE LOWER(COALESCE(id_user, '')) LIKE $1 OR LOWER(COALESCE(nama_user, '')) LIKE $1
            ORDER BY id_user LIMIT 100
            """,
            p,
        )
    else:
        rows = await fetch_all("SELECT id_user, nama_user FROM enterprise.userapp ORDER BY id_user LIMIT 100")
    return [HolderLookupItem(username=r["id_user"], name=r["nama_user"]) for r in rows]
