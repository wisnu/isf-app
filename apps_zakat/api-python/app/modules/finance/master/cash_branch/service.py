"""Kas Besar / Kas Cabang (`cashaccounttype='R'`) — baca (list/detail) + dispatcher otorisasi `cash_branch`.

[COA-KAS] Tulis hanya lewat save-and-submit; logika bersama di `master/cash_authz.py`. Query baca
memakai fungsi generik di `petty_cash.service` dengan discriminator `'R'`.
"""

from __future__ import annotations

from app.modules.finance.master import cash_authz
from app.modules.finance.master.petty_cash import service as _shared
from app.modules.finance.master.petty_cash.schema import PettyCashDetail, PettyCashList

CASH_TYPE = 'R'

get_lookup_branches = _shared.get_lookup_branches
get_lookup_currencies = _shared.get_lookup_currencies
get_lookup_gl_accounts = _shared.get_lookup_gl_accounts


async def list_cash_branch(
    search: str | None = None, page: int = 1, page_size: int = 25, scope_branch: str | None = None,
) -> PettyCashList:
    return await _shared.list_cash_accounts(CASH_TYPE, search, page, page_size, scope_branch)


async def get_cash_branch_detail(account_no: str, scope_branch: str | None = None) -> PettyCashDetail | None:
    return await _shared.get_cash_account_detail(CASH_TYPE, account_no, scope_branch)


async def create_from_payload(payload: dict, user_id: str, branch_code: str):
    """Dispatcher `cash_branch` (create/edit/delete, cashaccounttype='R')."""
    await cash_authz.dispatch(cash_authz.ENTITY_CASH_BRANCH, payload, user_id, branch_code)
    return None  # PK varchar (accountno), bukan integer


def submit_guard(payload: dict, branch_code: str, exclude_submission_id: int | None = None):
    return cash_authz.submit_guard(cash_authz.ENTITY_CASH_BRANCH, payload, branch_code, exclude_submission_id)
