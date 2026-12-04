from __future__ import annotations

from app.modules.fundraising.parameter.common import (
    LOCK_FIELD_OF_WORK,
    duplicate,
    escape_like,
    in_use,
    next_id,
    not_found,
    total_pages,
)
from app.modules.fundraising.parameter.field_of_work.schema import (
    FieldOfWorkBody,
    FieldOfWorkList,
    FieldOfWorkRow,
    Pagination,
)
from app.shared.db import fetch_all, fetch_one, transaction

_SELECT = (
    'SELECT fworkid AS field_of_work_id, fworkcode AS code, fworkname AS name, '
    'fnpwzcode AS npwz_code FROM fund.fieldofwork'
)


async def list_field_of_work(search: str | None, page: int, page_size: int) -> FieldOfWorkList:
    page = max(1, page)
    page_size = max(1, min(500, page_size))
    where = ''
    params: list = []
    if search and search.strip():
        params.append(f'%{escape_like(search.strip().lower())}%')
        where = "WHERE LOWER(COALESCE(fworkname, '')) LIKE $1 ESCAPE '\\'"

    count_row = await fetch_one(
        f'SELECT CAST(COUNT(*) AS INTEGER) AS c FROM fund.fieldofwork {where}', *params
    )
    total = int((count_row or {}).get('c', 0))
    lp, op = len(params) + 1, len(params) + 2
    rows = await fetch_all(
        f'{_SELECT} {where} ORDER BY fworkname, fworkid LIMIT ${lp} OFFSET ${op}',
        *params, page_size, (page - 1) * page_size,
    )
    return FieldOfWorkList(
        rows=[FieldOfWorkRow(**r) for r in rows],
        pagination=Pagination(
            page=page, page_size=page_size, total=total, total_pages=total_pages(total, page_size)
        ),
    )


async def get_field_of_work(field_of_work_id: int) -> FieldOfWorkRow | None:
    row = await fetch_one(f'{_SELECT} WHERE fworkid = $1', field_of_work_id)
    return FieldOfWorkRow(**row) if row else None


async def _assert_unique(conn, name: str, exclude_id: int | None) -> None:
    row = await fetch_one(
        'SELECT fworkid FROM fund.fieldofwork '
        'WHERE LOWER(TRIM(fworkname)) = LOWER($1) AND fworkid <> COALESCE($2, -1) LIMIT 1',
        name, exclude_id, conn=conn,
    )
    if row:
        raise duplicate(f'Bidang pekerjaan "{name}" sudah ada')


async def create_field_of_work(body: FieldOfWorkBody) -> int:
    async with transaction() as conn:
        new_id = await next_id(
            conn, lock_key=LOCK_FIELD_OF_WORK, table='fund.fieldofwork', id_column='fworkid'
        )
        await _assert_unique(conn, body.name, None)
        await conn.execute(
            'INSERT INTO fund.fieldofwork (fworkid, fworkname, fnpwzcode) VALUES ($1, $2, $3)',
            new_id, body.name, body.npwz_code or None,
        )
    return new_id


async def update_field_of_work(field_of_work_id: int, body: FieldOfWorkBody) -> None:
    async with transaction() as conn:
        await conn.execute('SELECT pg_advisory_xact_lock($1)', LOCK_FIELD_OF_WORK)
        if not await fetch_one(
            'SELECT fworkid FROM fund.fieldofwork WHERE fworkid = $1', field_of_work_id, conn=conn
        ):
            raise not_found('Bidang pekerjaan tidak ditemukan')
        await _assert_unique(conn, body.name, field_of_work_id)
        if 'npwz_code' in body.model_fields_set:
            await conn.execute(
                'UPDATE fund.fieldofwork SET fworkname = $1, fnpwzcode = $2 WHERE fworkid = $3',
                body.name, body.npwz_code or None, field_of_work_id,
            )
        else:
            # fnpwzcode & fworkcode dipertahankan
            await conn.execute(
                'UPDATE fund.fieldofwork SET fworkname = $1 WHERE fworkid = $2',
                body.name, field_of_work_id,
            )


async def delete_field_of_work(field_of_work_id: int) -> None:
    async with transaction() as conn:
        await conn.execute('SELECT pg_advisory_xact_lock($1)', LOCK_FIELD_OF_WORK)
        if not await fetch_one(
            'SELECT fworkid FROM fund.fieldofwork WHERE fworkid = $1', field_of_work_id, conn=conn
        ):
            raise not_found('Bidang pekerjaan tidak ditemukan')
        used = await fetch_one(
            'SELECT 1 AS x FROM fund.individualdonor WHERE fworkid = $1 LIMIT 1',
            field_of_work_id, conn=conn,
        )
        if used:
            raise in_use('Bidang pekerjaan tidak dapat dihapus, karena telah digunakan oleh data donatur individu')
        await conn.execute('DELETE FROM fund.fieldofwork WHERE fworkid = $1', field_of_work_id)
