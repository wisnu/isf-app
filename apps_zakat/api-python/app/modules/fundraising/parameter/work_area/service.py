from __future__ import annotations

from app.modules.fundraising.parameter.common import (
    LOCK_WORK_AREA,
    duplicate,
    escape_like,
    in_use,
    next_id,
    not_found,
    total_pages,
)
from app.modules.fundraising.parameter.work_area.schema import (
    Pagination,
    WorkAreaBody,
    WorkAreaList,
    WorkAreaRow,
)
from app.shared.db import fetch_all, fetch_one, transaction

_SELECT = 'SELECT workareaid AS work_area_id, workareacode AS code, workareaname AS name FROM fund.workarea'


async def list_work_areas(search: str | None, page: int, page_size: int) -> WorkAreaList:
    page = max(1, page)
    page_size = max(1, min(500, page_size))
    where = ''
    params: list = []
    if search and search.strip():
        params.append(f'%{escape_like(search.strip().lower())}%')
        where = "WHERE LOWER(COALESCE(workareaname, '')) LIKE $1 ESCAPE '\\'"

    count_row = await fetch_one(
        f'SELECT CAST(COUNT(*) AS INTEGER) AS c FROM fund.workarea {where}', *params
    )
    total = int((count_row or {}).get('c', 0))
    lp, op = len(params) + 1, len(params) + 2
    rows = await fetch_all(
        f'{_SELECT} {where} ORDER BY workareaname, workareaid LIMIT ${lp} OFFSET ${op}',
        *params, page_size, (page - 1) * page_size,
    )
    return WorkAreaList(
        rows=[WorkAreaRow(**r) for r in rows],
        pagination=Pagination(
            page=page, page_size=page_size, total=total, total_pages=total_pages(total, page_size)
        ),
    )


async def get_work_area(work_area_id: int) -> WorkAreaRow | None:
    row = await fetch_one(f'{_SELECT} WHERE workareaid = $1', work_area_id)
    return WorkAreaRow(**row) if row else None


async def _assert_unique(conn, name: str, exclude_id: int | None) -> None:
    row = await fetch_one(
        'SELECT workareaid FROM fund.workarea '
        'WHERE LOWER(TRIM(workareaname)) = LOWER($1) AND workareaid <> COALESCE($2, -1) LIMIT 1',
        name, exclude_id, conn=conn,
    )
    if row:
        raise duplicate(f'Kantor wilayah "{name}" sudah ada')


async def create_work_area(body: WorkAreaBody) -> int:
    async with transaction() as conn:
        # Lock dulu agar cek duplikat + MAX+1 serial terhadap request paralel.
        new_id = await next_id(conn, lock_key=LOCK_WORK_AREA, table='fund.workarea', id_column='workareaid')
        await _assert_unique(conn, body.name, None)
        await conn.execute(
            'INSERT INTO fund.workarea (workareaid, workareaname) VALUES ($1, $2)',
            new_id, body.name,
        )
    return new_id


async def update_work_area(work_area_id: int, body: WorkAreaBody) -> None:
    async with transaction() as conn:
        await conn.execute('SELECT pg_advisory_xact_lock($1)', LOCK_WORK_AREA)
        if not await fetch_one(
            'SELECT workareaid FROM fund.workarea WHERE workareaid = $1', work_area_id, conn=conn
        ):
            raise not_found('Kantor wilayah tidak ditemukan')
        await _assert_unique(conn, body.name, work_area_id)
        # code tidak disentuh (parity legacy)
        await conn.execute(
            'UPDATE fund.workarea SET workareaname = $1 WHERE workareaid = $2',
            body.name, work_area_id,
        )


async def delete_work_area(work_area_id: int) -> None:
    async with transaction() as conn:
        await conn.execute('SELECT pg_advisory_xact_lock($1)', LOCK_WORK_AREA)
        if not await fetch_one(
            'SELECT workareaid FROM fund.workarea WHERE workareaid = $1', work_area_id, conn=conn
        ):
            raise not_found('Kantor wilayah tidak ditemukan')
        used = await fetch_one(
            'SELECT 1 AS x FROM fund.individualdonor '
            'WHERE workareaid = $1 OR workareaidinitial = $1 LIMIT 1',
            work_area_id, conn=conn,
        )
        if used:
            raise in_use('Kantor wilayah tidak dapat dihapus, karena telah digunakan oleh data donatur individu')
        await conn.execute('DELETE FROM fund.workarea WHERE workareaid = $1', work_area_id)
