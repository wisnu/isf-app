"""Guard scoping branch untuk endpoint by-id domain distribution/fundraising/generalaffair (S1).

Dipakai di router SEBELUM memanggil service (GET/PUT/PATCH/DELETE `/{id}`):

    if not await in_scope(PROPOSAL, proposal_id, scope_branch):
        return not_found('Proposal tidak ditemukan')

- `scope_branch` kosong (user all-access) → tidak ada query tambahan, selalu True.
- `scope_branch` terisi (user single-branch) → `SELECT 1 ... AND <kolom_branch> = $n`;
  baris cabang lain diperlakukan sebagai tidak ada (404, tidak membocorkan keberadaan).

Setiap entitas = (SQL dasar dengan `WHERE <pk> = $1`, ekspresi kolom branch). Keduanya
konstanta kode, BUKAN input user. Tabel tanpa kolom branch di-JOIN ke induk yang punya.

Catatan: helper generik `in_scope` sebaiknya pindah ke `app/shared/scope.py`
(file bersama, di luar scope perubahan fase ini).
"""

from __future__ import annotations

from fastapi.responses import JSONResponse

from app.shared import db
from app.shared.response import err
from app.shared.scope import add_branch_filter

ScopeEntity = tuple[str, str]

# ── distribution ──────────────────────────────────────────────────────────────
# Mustahiq tidak punya kolom branch; cabang pemilik = program.customer.branchcode.
MUSTAHIQ: ScopeEntity = (
    'SELECT 1 FROM program.mustahiq m '
    'JOIN program.customer c ON c.customerid = m.customerid '
    'WHERE m.mustahiqid = $1',
    'c.branchcode',
)
PROPOSAL: ScopeEntity = (
    'SELECT 1 FROM program.proposal p WHERE p.proposalid = $1',
    'p.branchcode',
)
# Program rutin & non-rutin = program.mustahiqproduct.
MUSTAHIQ_PRODUCT: ScopeEntity = (
    'SELECT 1 FROM program.mustahiqproduct mp WHERE mp.mustahiqproductid = $1',
    'mp.branchcode',
)
REALIZATION: ScopeEntity = (
    'SELECT 1 FROM program.realization r WHERE r.realizationid = $1',
    'r.branchcode',
)
REALIZATION_MEMO: ScopeEntity = (
    'SELECT 1 FROM program.realizationmemo rm WHERE rm.realmemoid = $1',
    'rm.branchcode',
)
REALIZATION_RETURN: ScopeEntity = (
    'SELECT 1 FROM program.realizationreturn rr WHERE rr.returnid = $1',
    'rr.branchcode',
)
PARTNER: ScopeEntity = (
    'SELECT 1 FROM program.partner p WHERE p.partnerid = $1',
    'p.branchcode',
)
# program.visit tidak punya kolom branch: ikut program (mustahiqproduct), fallback
# ke cabang mustahiq (customer) bila kunjungan tanpa program.
VISIT: ScopeEntity = (
    'SELECT 1 FROM program.visit v '
    'LEFT JOIN program.mustahiqproduct mp ON mp.mustahiqproductid = v.mustahiqproductid '
    'LEFT JOIN program.mustahiq m ON m.mustahiqid = v.mustahiqid '
    'LEFT JOIN program.customer c ON c.customerid = m.customerid '
    'WHERE v.visitid = $1',
    'COALESCE(mp.branchcode, c.branchcode)',
)

# ── fundraising ───────────────────────────────────────────────────────────────
DONOR: ScopeEntity = (
    'SELECT 1 FROM fund.donor d WHERE d.donorid = $1',
    'd.branchcode',
)
# fund.bsz tidak punya kolom branch: ikut cabang donatur.
BSZ: ScopeEntity = (
    'SELECT 1 FROM fund.bsz b JOIN fund.donor d ON d.donorid = b.donorid WHERE b.bszid = $1',
    'd.branchcode',
)
TRANSACTION: ScopeEntity = (
    'SELECT 1 FROM transaction.transaction t WHERE t.transactionid = $1',
    't.branchcode',
)
TRANSACTION_ITEM: ScopeEntity = (
    'SELECT 1 FROM transaction.transactionitem ti '
    'JOIN transaction.transaction t ON t.transactionid = ti.transactionid '
    'WHERE ti.transactionitemid = $1',
    't.branchcode',
)

# ── generalaffair ─────────────────────────────────────────────────────────────
# Surat masuk/keluar = personalia.dokumen (+ dokumenmasuk/dokumenkeluar 1:1).
DOCUMENT: ScopeEntity = (
    'SELECT 1 FROM personalia.dokumen d WHERE d.dokumenid = $1',
    'd.branchcode',
)
FIXED_ASSET: ScopeEntity = (
    "SELECT 1 FROM personalia.depreciableasset d "
    "WHERE d.deprassetid = $1 AND d.deprassettype = 'F'",
    'd.branchcode',
)


async def in_scope(entity: ScopeEntity, entity_id: int, scope_branch: str | None) -> bool:
    """True bila tanpa scope, atau baris `entity_id` milik `scope_branch`."""
    if not scope_branch:
        return True
    base_sql, column = entity
    sql, params = add_branch_filter(base_sql, [entity_id], column, scope_branch)
    return await db.fetch_one(sql, *params) is not None


def not_found(message: str) -> JSONResponse:
    return JSONResponse(status_code=404, content=err('NOT_FOUND', message))
