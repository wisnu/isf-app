"""Scoping branch untuk endpoint by-id (S1, docs/todos/2026-12-04-001-security-hardening).

BFF mengirim query param `scope_branch` untuk user single-branch (lihat
bff-api `services/session_ctx.branch_scope`). Jika terisi, query by-id WAJIB
menambahkan filter branch; data di luar scope diperlakukan sebagai tidak ada (404).

Pola pakai di router:

    from app.shared.scope import ScopeBranch

    @router.get('/x/{id}')
    async def get_x(id: int, scope_branch: ScopeBranch = None):
        row = await service.get_x(id, scope_branch=scope_branch)
        if not row:
            return JSONResponse(status_code=404, content=err('NOT_FOUND', ...))

Pola pakai di SQL (repo/service):

    sql = "SELECT ... FROM t WHERE t.id = $1"
    params = [id]
    sql, params = add_branch_filter(sql, params, "t.branch_code", scope_branch)
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Query

ScopeBranch = Annotated[
    str | None,
    Query(description="Batasi ke branch ini (diisi BFF untuk user single-branch)"),
]


def add_branch_filter(
    sql: str, params: list, column: str, scope_branch: str | None
) -> tuple[str, list]:
    """Tambahkan `AND <column> = $n` bila `scope_branch` terisi.

    `sql` harus sudah punya klausa WHERE dan belum punya ORDER BY/LIMIT/RETURNING
    di belakang (tambahkan klausa itu setelah memanggil fungsi ini).
    `column` adalah konstanta dari kode, BUKAN input user.
    """
    if not scope_branch:
        return sql, params
    params = [*params, scope_branch]
    return f"{sql} AND {column} = ${len(params)}", params
