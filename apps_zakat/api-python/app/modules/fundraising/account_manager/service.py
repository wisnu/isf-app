"""ZIS Account Manager — baca (list/detail/lookup) + aktif/nonaktif langsung.

Tambah/ubah TIDAK di sini: lewat otorisasi save-and-submit; penulisnya `authorization.py`.
Diskriminator `fund.marketer.marketertype`: 'I' internal, 'E' external — selalu di WHERE.
"""

from __future__ import annotations

import logging
import math
from typing import Any

from fastapi import HTTPException

from app.modules.fundraising.account_manager.schema import (
    AccountManagerDetail,
    AccountManagerList,
    AccountManagerRow,
    Pagination,
    TargetOut,
)
from app.shared.db import execute, fetch_all, fetch_one, transaction
from app.shared.scope import add_branch_filter

logger = logging.getLogger(__name__)

KIND_TYPE = {'internal': 'I', 'external': 'E'}
ENTITY_BY_KIND = {'internal': 'zisam_internal', 'external': 'zisam_external'}
HOLD_STATUSES = ('PENDING', 'PROCESSING')

# Kolom legacy → alias English (rule 11). `join_date` ISO (ORDER BY aman).
_SELECT = """
    SELECT m.marketerid AS account_manager_id,
           m.marketercode AS account_manager_code,
           m.marketername AS name,
           m.marketeraddress AS address,
           m.marketermobilephone AS mobile_phone,
           m.employeeid AS employee_id,
           m.supervisiorid AS supervisor_id,
           s.marketername AS supervisor_name,
           m.jenismarketer AS marketer_kind,
           m.cpname AS cp_name,
           m.cpphonenumber AS cp_phone,
           to_char(m.joindate, 'YYYY-MM-DD') AS join_date,
           m.status AS status,
           m.branchcode AS branch_code
    FROM fund.marketer m
    LEFT JOIN fund.marketer s ON s.marketerid = m.supervisiorid
"""


def _like(term: str) -> str:
    esc = term.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
    return f'%{esc}%'


def _kind_of(type_code: str) -> str:
    return 'internal' if type_code == 'I' else 'external'


def _row(r: dict, kind: str) -> AccountManagerRow:
    d = dict(r)
    d['kind'] = kind
    return AccountManagerRow.model_validate(d)


async def list_account_managers(
    kind: str,
    *,
    search: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 25,
    scope_branch: str | None = None,
) -> dict:
    mtype = KIND_TYPE[kind]
    where = 'WHERE m.marketertype = $1'
    params: list[Any] = [mtype]
    if status in ('A', 'N'):
        params.append(status)
        where += f' AND m.status = ${len(params)}'
    if search and search.strip():
        params.append(_like(search.strip()))
        n = len(params)
        where += (
            f" AND (m.marketername ILIKE ${n} ESCAPE '\\' OR m.marketercode ILIKE ${n} ESCAPE '\\'"
            f" OR m.marketermobilephone ILIKE ${n} ESCAPE '\\')"
        )
    where, params = add_branch_filter(where, params, 'm.branchcode', scope_branch)

    total_row = await fetch_one(f'SELECT COUNT(*) AS total FROM fund.marketer m {where}', *params)
    total = int(total_row['total']) if total_row else 0

    limit_p = len(params) + 1
    rows = await fetch_all(
        f'{_SELECT} {where} ORDER BY m.marketername, m.marketerid '
        f'LIMIT ${limit_p} OFFSET ${limit_p + 1}',
        *params, page_size, (page - 1) * page_size,
    )
    out = AccountManagerList(
        rows=[_row(r, kind) for r in rows],
        pagination=Pagination(
            page=page, page_size=page_size, total=total,
            total_pages=max(1, math.ceil(total / page_size)) if total else 0,
        ),
    )
    return out.model_dump(mode='json')


async def get_account_manager(kind: str, account_manager_id: int, scope_branch: str | None = None) -> dict | None:
    """None bila tak ada / beda tipe / di luar scope cabang (→ 404)."""
    sql = f'{_SELECT} WHERE m.marketerid = $1 AND m.marketertype = $2'
    sql, params = add_branch_filter(sql, [account_manager_id, KIND_TYPE[kind]], 'm.branchcode', scope_branch)
    r = await fetch_one(sql, *params)
    if not r:
        return None
    targets = await fetch_all(
        'SELECT targetid AS target_id, year, targetamount AS target_amount, '
        'COALESCE(realizationamount, 0) AS realization_amount '
        'FROM fund.marketertarget WHERE marketerid = $1 ORDER BY year, targetid',
        account_manager_id,
    )
    d = dict(r)
    d['kind'] = kind
    d['targets'] = [TargetOut.model_validate(t) for t in targets]
    return AccountManagerDetail.model_validate(d).model_dump(mode='json')


async def lookup_employees(
    search: str | None = None, limit: int = 25, exclude_marketer_id: int | None = None,
) -> list[dict]:
    """Karyawan yang belum punya marketer Internal (+ milik `exclude_marketer_id` saat edit).

    Sumber: personalia.employee → personalia.individu. Filter `isactive` SENGAJA tidak dipakai
    (nilai valid belum terverifikasi dari kode/data; lihat laporan Q9).
    """
    params: list[Any] = []
    own = ''
    if exclude_marketer_id is not None:
        params.append(exclude_marketer_id)
        own = f' AND m.marketerid <> ${len(params)}'
    where = (
        'WHERE NOT EXISTS (SELECT 1 FROM fund.marketer m '
        f"WHERE m.marketertype = 'I' AND m.employeeid = e.employeeid{own})"
    )
    if search and search.strip():
        params.append(_like(search.strip()))
        n = len(params)
        where += f" AND (i.individuname ILIKE ${n} ESCAPE '\\' OR e.employeeid ILIKE ${n} ESCAPE '\\')"
    params.append(max(1, min(int(limit), 50)))
    rows = await fetch_all(
        'SELECT e.employeeid AS employee_id, i.individuname AS name, '
        # Minimisasi PII (review keamanan M1): alamat/HP pribadi TIDAK dikembalikan; validitas HP
        # dihitung di SQL. Server membaca ulang identitas karyawan saat guard & dispatcher.
        'CASE WHEN length(trim(COALESCE(i.mobilenumberpersonal, \'\'))) BETWEEN 1 AND 14 '
        'THEN TRUE ELSE FALSE END AS mobile_phone_valid '
        'FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid '
        f'{where} ORDER BY i.individuname, e.employeeid LIMIT ${len(params)}',
        *params,
    )
    out = [
        {
            'employee_id': r['employee_id'],
            'name': r.get('name'),
            # HP kosong / >14 karakter ditolak server (Q11) — petunjuk untuk UI.
            'mobile_phone_valid': bool(r.get('mobile_phone_valid')),
        }
        for r in rows
    ]
    return out


async def lookup_supervisors(exclude_id: int | None = None) -> list[dict]:
    """Supervisor = marketer aktif (global lintas cabang/tipe). Hanya id/kode/nama/jenis."""
    params: list[Any] = []
    where = "WHERE status = 'A'"
    if exclude_id is not None:
        params.append(exclude_id)
        where += f' AND marketerid <> ${len(params)}'
    rows = await fetch_all(
        'SELECT marketerid AS account_manager_id, marketercode AS code, marketername AS name, '
        f"marketertype AS mtype FROM fund.marketer {where} ORDER BY marketername, marketerid",
        *params,
    )
    return [
        {'account_manager_id': r['account_manager_id'], 'code': r['code'],
         'name': r['name'], 'kind': _kind_of(r['mtype'])}
        for r in rows
    ]


async def set_status(
    kind: str, account_manager_id: int, status: str, actor: str | None = None,
    scope_branch: str | None = None,
) -> dict | None:
    """Aktif/nonaktif langsung (parity legacy). None → tak ada/di luar scope (404).

    409 bila ada submission PENDING/PROCESSING untuk id ini; status sama → no-op (idempoten).
    Log hanya id + perubahan status (tanpa PII).
    """
    if status not in ('A', 'N'):
        raise ValueError('Status harus A atau N')
    async with transaction() as conn:
        sql = 'SELECT marketerid, status FROM fund.marketer WHERE marketerid = $1 AND marketertype = $2'
        sql, params = add_branch_filter(sql, [account_manager_id, KIND_TYPE[kind]], 'branchcode', scope_branch)
        row = await fetch_one(sql + ' FOR UPDATE', *params, conn=conn)
        if not row:
            return None
        if row['status'] == status:
            return {'account_manager_id': account_manager_id, 'status': status}
        pending = await fetch_one(
            'SELECT s.id FROM otorisasi.submission s '
            'WHERE s.entity_type = $1 AND s.status = ANY(CAST($2 AS TEXT[])) '
            "AND s.payload->>'account_manager_id' = $3 LIMIT 1",
            ENTITY_BY_KIND[kind], list(HOLD_STATUSES), str(account_manager_id), conn=conn,
        )
        if pending:
            raise HTTPException(
                409,
                'ZIS Account Manager ini masih memiliki perubahan yang menunggu otorisasi. '
                'Selesaikan (otorisasi/tolak) terlebih dahulu.',
            )
        await execute(
            'UPDATE fund.marketer SET status = $1 WHERE marketerid = $2',
            status, account_manager_id, conn=conn,
        )
    logger.info('zisam.set_status id=%s %s->%s by=%s', account_manager_id, row['status'], status, actor)
    return {'account_manager_id': account_manager_id, 'status': status}
