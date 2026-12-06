"""Asyncpg repository queries for GA Fixed Assets & Depreciation."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from app.shared.db import fetch_all, fetch_one, get_pool


def escape_like(value: str) -> str:
    """Escape SQL LIKE wildcards so user input cannot inject % or _."""
    return value.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


async def _fetch_all(query: str, *args: Any, conn: Any = None) -> list[dict]:
    return await fetch_all(query, *args, conn=conn)


async def _fetch_one(query: str, *args: Any, conn: Any = None) -> dict | None:
    return await fetch_one(query, *args, conn=conn)


async def _fetch_val(query: str, *args: Any, conn: Any = None) -> Any:
    if conn is not None:
        return await conn.fetchval(query, *args)
    async with get_pool().acquire() as c:
        return await c.fetchval(query, *args)


async def _execute(query: str, *args: Any, conn: Any) -> None:
    await conn.execute(query, *args)


# ── Asset Types & GL Interface ────────────────────────────────────────────────

async def list_asset_type_groups() -> list[dict]:
    return await _fetch_all(
        """
        SELECT
            fatypeid AS asset_type_id,
            fatypecode AS code,
            fatypename AS name,
            fatypedescription AS description
        FROM personalia.fixedassettype
        WHERE isdetail = 'F'
        ORDER BY fatypeid
        """
    )


async def list_asset_types(
    *,
    search: str | None = None,
    parent_type_id: int | None = None,
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[dict], int]:
    conds = ["ft.isdetail = 'T'"]
    params: list[Any] = []

    if search and search.strip():
        params.append(f"%{escape_like(search.strip().lower())}%")
        idx = len(params)
        conds.append(
            f"(LOWER(COALESCE(ft.fatypename, '')) LIKE ${idx} ESCAPE '\\' "
            f"OR LOWER(COALESCE(ft.fatypecode, '')) LIKE ${idx} ESCAPE '\\')"
        )

    if parent_type_id is not None:
        params.append(parent_type_id)
        conds.append(f"ft.parenttypeid = ${len(params)}")

    where = 'WHERE ' + ' AND '.join(conds)
    total_row = await _fetch_one(
        f"SELECT COUNT(*) AS cnt FROM personalia.fixedassettype ft {where}",
        *params,
    )
    total = int(total_row['cnt']) if total_row else 0

    offset = (page - 1) * page_size
    limit_idx = len(params) + 1
    offset_idx = len(params) + 2
    rows = await _fetch_all(
        f"""
        SELECT
            ft.fatypeid AS asset_type_id,
            ft.fatypecode AS code,
            ft.fatypename AS name,
            ft.fatypedescription AS description,
            ft.parenttypeid AS parent_type_id,
            pt.fatypecode AS parent_type_code,
            pt.fatypename AS parent_type_name,
            COALESCE(ft.fatypedepreciationtime, 0) AS depreciation_months,
            COALESCE(ft.isdepreciable, CASE WHEN COALESCE(ft.fatypedepreciationtime, 0) > 0 THEN 'T' ELSE 'F' END) AS is_depreciable,
            ft.glicontainerid AS gli_container_id
        FROM personalia.fixedassettype ft
        LEFT JOIN personalia.fixedassettype pt ON pt.fatypeid = ft.parenttypeid
        {where}
        ORDER BY ft.fatypename ASC, ft.fatypeid ASC
        LIMIT ${limit_idx} OFFSET ${offset_idx}
        """,
        *params,
        page_size,
        offset,
    )
    return rows, total


async def get_asset_type(type_id: int, *, conn: Any = None) -> dict | None:
    row = await _fetch_one(
        """
        SELECT
            ft.fatypeid AS asset_type_id,
            ft.fatypecode AS code,
            ft.fatypename AS name,
            ft.fatypedescription AS description,
            ft.parenttypeid AS parent_type_id,
            pt.fatypecode AS parent_type_code,
            pt.fatypename AS parent_type_name,
            COALESCE(ft.fatypedepreciationtime, 0) AS depreciation_months,
            COALESCE(ft.isdepreciable, CASE WHEN COALESCE(ft.fatypedepreciationtime, 0) > 0 THEN 'T' ELSE 'F' END) AS is_depreciable,
            ft.glicontainerid AS gli_container_id
        FROM personalia.fixedassettype ft
        LEFT JOIN personalia.fixedassettype pt ON pt.fatypeid = ft.parenttypeid
        WHERE ft.fatypeid = $1 AND ft.isdetail = 'T'
        """,
        type_id,
        conn=conn,
    )
    if not row:
        return None
    members: list[dict] = []
    if row.get('gli_container_id'):
        members = await _fetch_all(
            """
            SELECT
                glimemberid AS gli_member_id,
                glimembercode AS code,
                description,
                accountcode AS account_code,
                accountname AS account_name
            FROM personalia.glinterfacemember
            WHERE glicontainerid = $1
            ORDER BY glimemberid
            """,
            row['gli_container_id'],
            conn=conn,
        )
    row['gl_interfaces'] = members
    return row


async def get_parent_asset_type(parent_type_id: int, *, conn: Any = None) -> dict | None:
    return await _fetch_one(
        """
        SELECT fatypeid AS asset_type_id, fatypecode AS code, fatypename AS name
        FROM personalia.fixedassettype
        WHERE fatypeid = $1 AND isdetail = 'F'
        """,
        parent_type_id,
        conn=conn,
    )


async def get_asset_type_by_name(name: str, *, exclude_id: int | None = None, conn: Any = None) -> dict | None:
    params: list[Any] = [name.strip().upper()]
    sql = "SELECT fatypeid FROM personalia.fixedassettype WHERE UPPER(fatypename) = $1 AND isdetail = 'T'"
    if exclude_id is not None:
        params.append(exclude_id)
        sql += f" AND fatypeid <> ${len(params)}"
    return await _fetch_one(sql + " LIMIT 1", *params, conn=conn)


async def lookup_coa_detail(search: str | None = None, limit: int = 50) -> list[dict]:
    limit = max(1, min(50, limit))
    params: list[Any] = []
    where = "WHERE is_detail = 'T'"
    if search and search.strip():
        params.append(f"%{escape_like(search.strip().lower())}%")
        idx = len(params)
        where += (
            f" AND (LOWER(account_code) LIKE ${idx} ESCAPE '\\' "
            f"OR LOWER(COALESCE(account_name, '')) LIKE ${idx} ESCAPE '\\')"
        )
    params.append(limit)
    return await _fetch_all(
        f"""
        SELECT account_code, account_name
        FROM transaction.account
        {where}
        ORDER BY account_code ASC
        LIMIT ${len(params)}
        """,
        *params,
    )


async def get_valid_coa_map(account_codes: list[str], *, conn: Any = None) -> dict[str, str]:
    codes = sorted({c.strip() for c in account_codes if c and c.strip()})
    if not codes:
        return {}
    rows = await _fetch_all(
        """
        SELECT account_code, account_name
        FROM transaction.account
        WHERE is_detail = 'T' AND account_code = ANY(CAST($1 AS TEXT[]))
        """,
        codes,
        conn=conn,
    )
    return {r['account_code']: (r.get('account_name') or '') for r in rows}


async def insert_asset_type(
    conn: Any,
    *,
    name: str,
    code: str | None,
    description: str | None,
    parent_type_id: int,
    depreciation_months: int,
    is_depreciable: str,
) -> tuple[int, int]:
    container_id = int(await _fetch_val("SELECT nextval('personalia.seq_glinterfacecontainer')", conn=conn))
    type_id = int(await _fetch_val("SELECT nextval('personalia.seq_fixedassettype')", conn=conn))
    resolved_code = code or f"FA{type_id:04d}"[:10]
    await _execute(
        """
        INSERT INTO personalia.glinterfacecontainer (glicontainerid, glicontainercode, glicontainername)
        VALUES ($1, $2, $3)
        """,
        container_id,
        resolved_code,
        name[:50],
        conn=conn,
    )
    await _execute(
        """
        INSERT INTO personalia.fixedassettype (
            fatypeid, fatypecode, fatypename, fatypedescription,
            parenttypeid, isdetail, isdepreciable, fatypedepreciationtime, glicontainerid
        )
        VALUES ($1, $2, $3, $4, $5, 'T', $6, $7, $8)
        """,
        type_id,
        resolved_code,
        name,
        description or name,
        parent_type_id,
        is_depreciable,
        depreciation_months,
        container_id,
        conn=conn,
    )
    return type_id, container_id


async def update_asset_type(
    conn: Any,
    *,
    type_id: int,
    name: str,
    code: str | None,
    description: str | None,
    parent_type_id: int,
    depreciation_months: int,
    is_depreciable: str,
    container_id: int | None,
) -> int:
    if not container_id:
        container_id = int(await _fetch_val("SELECT nextval('personalia.seq_glinterfacecontainer')", conn=conn))
        await _execute(
            """
            INSERT INTO personalia.glinterfacecontainer (glicontainerid, glicontainercode, glicontainername)
            VALUES ($1, $2, $3)
            """,
            container_id,
            code or f"FA{type_id:04d}"[:10],
            name[:50],
            conn=conn,
        )
    await _execute(
        """
        UPDATE personalia.fixedassettype
        SET fatypecode = COALESCE($2, fatypecode),
            fatypename = $3,
            fatypedescription = $4,
            parenttypeid = $5,
            isdepreciable = $6,
            fatypedepreciationtime = $7,
            glicontainerid = $8
        WHERE fatypeid = $1 AND isdetail = 'T'
        """,
        type_id,
        code,
        name,
        description or name,
        parent_type_id,
        is_depreciable,
        depreciation_months,
        container_id,
        conn=conn,
    )
    return container_id


async def upsert_gli_members(conn: Any, container_id: int, members: list[dict]) -> None:
    existing_rows = await _fetch_all(
        """
        SELECT glimemberid, glimembercode
        FROM personalia.glinterfacemember
        WHERE glicontainerid = $1
        """,
        container_id,
        conn=conn,
    )
    by_code = {r['glimembercode']: int(r['glimemberid']) for r in existing_rows}
    for m in members:
        code = m['code']
        desc = m['description']
        acct_code = m.get('account_code') or ''
        acct_name = m.get('account_name') or ''
        if code in by_code:
            await _execute(
                """
                UPDATE personalia.glinterfacemember
                SET description = $2, accountcode = $3, accountname = $4
                WHERE glimemberid = $1
                """,
                by_code[code],
                desc,
                acct_code,
                acct_name,
                conn=conn,
            )
        else:
            member_id = int(await _fetch_val("SELECT nextval('personalia.seq_glinterfacemember')", conn=conn))
            await _execute(
                """
                INSERT INTO personalia.glinterfacemember (
                    glimemberid, glicontainerid, glimembercode, description, accountcode, accountname
                )
                VALUES ($1, $2, $3, $4, $5, $6)
                """,
                member_id,
                container_id,
                code,
                desc,
                acct_code,
                acct_name,
                conn=conn,
            )


# ── Fixed Assets CRUD ─────────────────────────────────────────────────────────

async def lookup_asset_types() -> list[dict]:
    return await _fetch_all(
        """
        SELECT
            ft.fatypeid AS asset_type_id,
            ft.fatypecode AS code,
            ft.fatypename AS name,
            ft.parenttypeid AS parent_type_id,
            pt.fatypecode AS parent_type_code,
            pt.fatypename AS parent_type_name,
            COALESCE(ft.fatypedepreciationtime, 0) AS depreciation_months,
            COALESCE(ft.isdepreciable, CASE WHEN COALESCE(ft.fatypedepreciationtime, 0) > 0 THEN 'T' ELSE 'F' END) AS is_depreciable
        FROM personalia.fixedassettype ft
        LEFT JOIN personalia.fixedassettype pt ON pt.fatypeid = ft.parenttypeid
        WHERE ft.isdetail = 'T'
        ORDER BY ft.fatypename ASC
        """
    )


async def lookup_branches() -> list[dict]:
    return await _fetch_all(
        """
        SELECT branch_code, branchname AS branch_name
        FROM transaction.branchlocation
        ORDER BY branch_code ASC
        """
    )


async def list_assets(
    *,
    search: str | None = None,
    asset_type_id: int | None = None,
    category: str | None = None,
    status: str | None = None,
    branch_code: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[dict], int]:
    conds = ["d.deprassettype = 'F'"]
    params: list[Any] = []

    if branch_code:
        params.append(branch_code)
        conds.append(f"d.branchcode = ${len(params)}")

    if search and search.strip():
        params.append(f"%{escape_like(search.strip().lower())}%")
        idx = len(params)
        conds.append(
            f"(LOWER(COALESCE(d.deprassetname, '')) LIKE ${idx} ESCAPE '\\' "
            f"OR LOWER(COALESCE(d.deprassetregnumber, '')) LIKE ${idx} ESCAPE '\\')"
        )

    if asset_type_id is not None:
        params.append(asset_type_id)
        conds.append(f"f.fatypeid = ${len(params)}")

    if category and category in ('T', 'K'):
        params.append(category)
        conds.append(f"f.fixedassetcategory = ${len(params)}")

    if status and status in ('1', '2'):
        params.append(status)
        conds.append(f"f.fixedassetstatus = ${len(params)}")

    where = 'WHERE ' + ' AND '.join(conds)
    total_row = await _fetch_one(
        f"""
        SELECT COUNT(*) AS cnt
        FROM personalia.depreciableasset d
        INNER JOIN personalia.fixedasset f ON f.deprassetid = d.deprassetid
        {where}
        """,
        *params,
    )
    total = int(total_row['cnt']) if total_row else 0

    offset = (page - 1) * page_size
    limit_idx = len(params) + 1
    offset_idx = len(params) + 2
    rows = await _fetch_all(
        f"""
        SELECT
            d.deprassetid AS asset_id,
            d.deprassetregnumber AS register_number,
            d.deprassetname AS name,
            f.fatypeid AS asset_type_id,
            ft.fatypename AS asset_type_name,
            pt.fatypecode AS parent_type_code,
            f.fixedassetcategory AS category,
            f.fundentity AS fund_entity,
            f.model,
            CAST(CAST(d.registerdate AS DATE) AS VARCHAR) AS register_date,
            CAST(COALESCE(f.initvalue, 0) AS FLOAT8) AS init_value,
            CAST(COALESCE(d.depreciationaccumvalue, 0) AS FLOAT8) AS depreciation_accum_value,
            CAST(COALESCE(f.bookvalue, 0) AS FLOAT8) AS book_value,
            COALESCE(d.depreciationsequence, 0) AS depreciation_sequence,
            d.deprassetstate AS depreciation_state,
            f.fixedassetstatus AS status,
            d.branchcode AS branch_code
        FROM personalia.depreciableasset d
        INNER JOIN personalia.fixedasset f ON f.deprassetid = d.deprassetid
        LEFT JOIN personalia.fixedassettype ft ON ft.fatypeid = f.fatypeid
        LEFT JOIN personalia.fixedassettype pt ON pt.fatypeid = ft.parenttypeid
        {where}
        ORDER BY d.deprassetid DESC
        LIMIT ${limit_idx} OFFSET ${offset_idx}
        """,
        *params,
        page_size,
        offset,
    )
    return rows, total


async def get_asset_by_id(
    asset_id: int,
    *,
    scope_branch: str | None = None,
    conn: Any = None,
    for_update: bool = False,
) -> dict | None:
    params: list[Any] = [asset_id]
    branch_clause = ''
    if scope_branch:
        params.append(scope_branch)
        branch_clause = f" AND d.branchcode = ${len(params)}"
    lock_clause = ' FOR UPDATE OF d, f' if for_update else ''
    return await _fetch_one(
        f"""
        SELECT
            d.deprassetid AS asset_id,
            d.deprassetregnumber AS register_number,
            d.deprassetname AS name,
            d.branchcode AS branch_code,
            b.branchname AS branch_name,
            d.inputuser AS input_user,
            CAST(CAST(d.inputdate AS DATE) AS VARCHAR) AS input_date,
            CAST(CAST(d.registerdate AS DATE) AS VARCHAR) AS register_date,
            COALESCE(d.depreciationsequence, 0) AS depreciation_sequence,
            d.deprassetstate AS depreciation_state,
            CAST(COALESCE(d.depreciationaccumvalue, 0) AS FLOAT8) AS depreciation_accum_value,
            f.fatypeid AS asset_type_id,
            ft.fatypename AS asset_type_name,
            COALESCE(ft.fatypedepreciationtime, 0) AS depreciation_months,
            COALESCE(ft.isdepreciable, CASE WHEN COALESCE(ft.fatypedepreciationtime, 0) > 0 THEN 'T' ELSE 'F' END) AS is_depreciable,
            pt.fatypecode AS parent_type_code,
            pt.fatypename AS parent_type_name,
            f.model,
            f.description,
            f.fixedassetcategory AS category,
            f.fundentity AS fund_entity,
            CAST(COALESCE(f.initvalue, 0) AS FLOAT8) AS init_value,
            CAST(COALESCE(f.bookvalue, 0) AS FLOAT8) AS book_value,
            CAST(COALESCE(f.depreciationvalue, 0) AS FLOAT8) AS depreciation_value,
            CAST(CAST(f.lastdeprdate AS DATE) AS VARCHAR) AS last_depr_date,
            CAST(CAST(f.nextdeprdate AS DATE) AS VARCHAR) AS next_depr_date,
            COALESCE(f.isinsured, 'F') AS is_insured,
            CAST(CAST(f.insuranceduedate AS DATE) AS VARCHAR) AS insurance_due_date,
            CAST(CAST(f.stnkduedate AS DATE) AS VARCHAR) AS stnk_due_date,
            f.fixedassetstatus AS status,
            CAST(CAST(f.retiredate AS DATE) AS VARCHAR) AS retire_date,
            f.retirereason AS retire_reason,
            f.retiredescription AS retire_description
        FROM personalia.depreciableasset d
        INNER JOIN personalia.fixedasset f ON f.deprassetid = d.deprassetid
        LEFT JOIN personalia.fixedassettype ft ON ft.fatypeid = f.fatypeid
        LEFT JOIN personalia.fixedassettype pt ON pt.fatypeid = ft.parenttypeid
        LEFT JOIN transaction.branchlocation b ON b.branch_code = d.branchcode
        WHERE d.deprassetid = $1 AND d.deprassettype = 'F' {branch_clause}
        {lock_clause}
        """,
        *params,
        conn=conn,
    )


async def get_asset_depreciation_history(asset_id: int, *, conn: Any = None) -> list[dict]:
    return await _fetch_all(
        """
        SELECT
            ati.transactionitemid AS transaction_item_id,
            CAST(CAST(ati.deprperiode AS DATE) AS VARCHAR) AS depr_periode,
            ati.deprsequence AS depr_sequence,
            ati.deprcostaccount AS depr_cost_account,
            ati.depraccount AS depr_account,
            ti.description,
            CAST(COALESCE(ti.amount, 0) AS FLOAT8) AS amount,
            pt.transactionno AS transaction_no,
            pt.core_transactionid AS core_transaction_id
        FROM personalia.assettransactionitem ati
        INNER JOIN personalia.transactionitem ti ON ti.transactionitemid = ati.transactionitemid
        LEFT JOIN personalia.transaction pt ON pt.transactionid = ti.transactionid
        WHERE ati.deprassetid = $1 AND ati.assettransitemtype = 'D'
        ORDER BY ati.deprperiode ASC, ati.transactionitemid ASC
        """,
        asset_id,
        conn=conn,
    )


async def exists_register_number(
    register_number: str,
    *,
    exclude_asset_id: int | None = None,
    conn: Any = None,
) -> bool:
    params: list[Any] = [register_number.strip().upper()]
    sql = (
        "SELECT 1 FROM personalia.depreciableasset "
        "WHERE UPPER(deprassetregnumber) = $1 AND deprassettype = 'F'"
    )
    if exclude_asset_id is not None:
        params.append(exclude_asset_id)
        sql += f" AND deprassetid <> ${len(params)}"
    row = await _fetch_one(sql + " LIMIT 1", *params, conn=conn)
    return row is not None


async def insert_fixed_asset(
    conn: Any,
    *,
    register_number: str,
    register_date: date,
    input_user: str,
    name: str,
    branch_code: str,
    depr_state: str,
    asset_type_id: int,
    book_value: Decimal,
    init_value: Decimal,
    depreciation_value: Decimal,
    model: str | None,
    description: str | None,
    next_depr_date: date | None,
    is_insured: str,
    insurance_due_date: date | None,
    stnk_due_date: date | None,
    category: str,
    fund_entity: int | None,
) -> int:
    asset_id = int(await _fetch_val("SELECT nextval('personalia.seq_depreciableasset')", conn=conn))
    now_naive = datetime.utcnow()
    await _execute(
        """
        INSERT INTO personalia.depreciableasset (
            deprassetid, deprassetregnumber, registerdate, inputdate, inputuser,
            deprassettype, deprassetname, branchcode, depreciationsequence,
            deprassetstate, depreciationaccumvalue
        )
        VALUES ($1, $2, $3, $4, $5, 'F', $6, $7, 0, $8, 0)
        """,
        asset_id,
        register_number,
        register_date,
        now_naive,
        input_user,
        name,
        branch_code,
        depr_state,
        conn=conn,
    )
    await _execute(
        """
        INSERT INTO personalia.fixedasset (
            deprassetid, isparent, parentid, fatypeid, bookvalue, initvalue,
            depreciationvalue, model, description, lastdeprdate, nextdeprdate,
            isinsured, insuranceduedate, stnkduedate, fixedassetcategory,
            fundentity, fixedassetstatus
        )
        VALUES ($1, 'F', NULL, $2, $3, $4, $5, $6, $7, NULL, $8, $9, $10, $11, $12, $13, '1')
        """,
        asset_id,
        asset_type_id,
        book_value,
        init_value,
        depreciation_value,
        model,
        description,
        next_depr_date,
        is_insured,
        insurance_due_date,
        stnk_due_date,
        category,
        fund_entity,
        conn=conn,
    )
    return asset_id


async def update_fixed_asset(
    conn: Any,
    *,
    asset_id: int,
    register_number: str,
    register_date: date,
    name: str,
    depr_state: str,
    asset_type_id: int,
    book_value: Decimal,
    init_value: Decimal,
    depreciation_value: Decimal,
    model: str | None,
    description: str | None,
    next_depr_date: date | None,
    last_depr_date: date | None,
    is_insured: str,
    insurance_due_date: date | None,
    stnk_due_date: date | None,
    category: str,
    fund_entity: int | None,
    status: str,
    retire_date: date | None,
    retire_reason: str | None,
    retire_description: str | None,
) -> None:
    await _execute(
        """
        UPDATE personalia.depreciableasset
        SET deprassetregnumber = $2,
            registerdate = $3,
            deprassetname = $4,
            deprassetstate = $5
        WHERE deprassetid = $1 AND deprassettype = 'F'
        """,
        asset_id,
        register_number,
        register_date,
        name,
        depr_state,
        conn=conn,
    )
    await _execute(
        """
        UPDATE personalia.fixedasset
        SET fatypeid = $2,
            bookvalue = $3,
            initvalue = $4,
            depreciationvalue = $5,
            model = $6,
            description = $7,
            lastdeprdate = $8,
            nextdeprdate = $9,
            isinsured = $10,
            insuranceduedate = $11,
            stnkduedate = $12,
            fixedassetcategory = $13,
            fundentity = $14,
            fixedassetstatus = $15,
            retiredate = $16,
            retirereason = $17,
            retiredescription = $18
        WHERE deprassetid = $1
        """,
        asset_id,
        asset_type_id,
        book_value,
        init_value,
        depreciation_value,
        model,
        description,
        last_depr_date,
        next_depr_date,
        is_insured,
        insurance_due_date,
        stnk_due_date,
        category,
        fund_entity,
        status,
        retire_date,
        retire_reason,
        retire_description,
        conn=conn,
    )


# ── Depreciation & Accounting Queries ─────────────────────────────────────────

async def list_accounting_years() -> list[dict]:
    return await _fetch_all(
        """
        SELECT
            periode_code,
            description,
            periode_status
        FROM transaction.accountingyear
        ORDER BY periode_code ASC
        """
    )


async def get_active_accounting_day(*, conn: Any = None) -> dict | None:
    return await _fetch_one(
        """
        SELECT
            periode_code,
            fl_accountingperiode,
            fl_accountingyear,
            datevalue,
            periode_status
        FROM transaction.accountingday
        WHERE periode_status = 'A'
        ORDER BY datevalue DESC
        LIMIT 1
        """,
        conn=conn,
    )


async def get_accounting_year(year: int, *, conn: Any = None) -> dict | None:
    return await _fetch_one(
        """
        SELECT periode_code, description, periode_status
        FROM transaction.accountingyear
        WHERE periode_code = $1
        LIMIT 1
        """,
        str(year),
        conn=conn,
    )


async def list_depreciable_assets(
    branch_code: str,
    cutoff_date: date,
    *,
    conn: Any = None,
    for_update: bool = False,
) -> list[dict]:
    lock_clause = ' FOR UPDATE OF d, f' if for_update else ''
    return await _fetch_all(
        f"""
        SELECT
            d.deprassetid AS asset_id,
            d.deprassetregnumber AS register_number,
            d.deprassetname AS asset_name,
            d.branchcode AS branch_code,
            COALESCE(d.depreciationsequence, 0) AS depreciation_sequence,
            COALESCE(d.depreciationaccumvalue, 0) AS depreciation_accum_value,
            d.deprassetstate AS depreciation_state,
            f.fatypeid AS asset_type_id,
            f.fixedassetcategory AS category,
            f.fundentity AS fund_entity,
            f.model,
            f.initvalue AS init_value,
            f.bookvalue AS book_value,
            f.depreciationvalue AS depreciation_value,
            CAST(f.nextdeprdate AS DATE) AS next_depr_date,
            CAST(f.lastdeprdate AS DATE) AS last_depr_date,
            f.fixedassetstatus AS status,
            CAST(f.retiredate AS DATE) AS retire_date,
            ft.fatypename AS asset_type_name,
            COALESCE(ft.fatypedepreciationtime, 0) AS depreciation_months,
            COALESCE(ft.isdepreciable, CASE WHEN COALESCE(ft.fatypedepreciationtime, 0) > 0 THEN 'T' ELSE 'F' END) AS is_depreciable,
            ft.glicontainerid AS gli_container_id
        FROM personalia.depreciableasset d
        INNER JOIN personalia.fixedasset f ON f.deprassetid = d.deprassetid
        LEFT JOIN personalia.fixedassettype ft ON ft.fatypeid = f.fatypeid
        WHERE d.deprassettype = 'F'
          AND d.deprassetstate = 'A'
          AND f.fixedassetstatus = '1'
          AND d.branchcode = $1
          AND f.nextdeprdate IS NOT NULL
          AND CAST(f.nextdeprdate AS DATE) <= $2
        ORDER BY d.deprassetid ASC
        {lock_clause}
        """,
        branch_code,
        cutoff_date,
        conn=conn,
    )


async def get_gli_members_by_containers(container_ids: list[int], *, conn: Any = None) -> dict[int, dict[str, dict]]:
    ids = sorted({int(c) for c in container_ids if c})
    if not ids:
        return {}
    rows = await _fetch_all(
        """
        SELECT
            glicontainerid,
            glimembercode,
            description,
            accountcode,
            accountname
        FROM personalia.glinterfacemember
        WHERE glicontainerid = ANY(CAST($1 AS INT[]))
        """,
        ids,
        conn=conn,
    )
    out: dict[int, dict[str, dict]] = {}
    for r in rows:
        cid = int(r['glicontainerid'])
        out.setdefault(cid, {})[r['glimembercode']] = r
    return out


async def get_account_instances(
    branch_code: str,
    account_codes: list[str],
    *,
    conn: Any = None,
) -> dict[str, int]:
    codes = sorted({c.strip() for c in account_codes if c and c.strip()})
    if not codes:
        return {}
    rows = await _fetch_all(
        """
        SELECT account_code, accountinstance_id
        FROM transaction.accountinstance
        WHERE branch_code = $1
          AND currency_code = 'IDR'
          AND account_code = ANY(CAST($2 AS TEXT[]))
        ORDER BY accountinstance_id ASC
        """,
        branch_code,
        codes,
        conn=conn,
    )
    return {r['account_code']: int(r['accountinstance_id']) for r in rows}


async def get_existing_depr_periods(asset_ids: list[int], *, conn: Any = None) -> set[tuple[int, date]]:
    ids = sorted({int(a) for a in asset_ids if a})
    if not ids:
        return set()
    rows = await _fetch_all(
        """
        SELECT deprassetid, CAST(deprperiode AS DATE) AS depr_periode
        FROM personalia.assettransactionitem
        WHERE assettransitemtype = 'D'
          AND deprassetid = ANY(CAST($1 AS INT[]))
        """,
        ids,
        conn=conn,
    )
    out: set[tuple[int, date]] = set()
    for r in rows:
        dp = r.get('depr_periode')
        if isinstance(dp, datetime):
            dp = dp.date()
        if isinstance(dp, date):
            out.add((int(r['deprassetid']), dp))
    return out


async def insert_depreciation_log(conn: Any, *, process_date: date, user_id: str) -> int:
    process_id = int(await _fetch_val("SELECT nextval('personalia.seq_depreciationprocesslog')", conn=conn))
    now_naive = datetime.utcnow()
    await _execute(
        """
        INSERT INTO personalia.depreciationprocesslog (processid, processdate, userid, processtime)
        VALUES ($1, $2, $3, $4)
        """,
        process_id,
        process_date,
        user_id,
        now_naive,
        conn=conn,
    )
    return process_id


async def update_asset_after_depreciation(
    conn: Any,
    *,
    asset_id: int,
    new_sequence: int,
    new_accum: Decimal,
    new_book_value: Decimal,
    new_state: str,
    last_depr_date: date,
    next_depr_date: date,
) -> None:
    await _execute(
        """
        UPDATE personalia.depreciableasset
        SET depreciationsequence = $2,
            depreciationaccumvalue = $3,
            deprassetstate = $4
        WHERE deprassetid = $1 AND deprassettype = 'F'
        """,
        asset_id,
        new_sequence,
        new_accum,
        new_state,
        conn=conn,
    )
    await _execute(
        """
        UPDATE personalia.fixedasset
        SET bookvalue = $2,
            lastdeprdate = $3,
            nextdeprdate = $4
        WHERE deprassetid = $1
        """,
        asset_id,
        new_book_value,
        last_depr_date,
        next_depr_date,
        conn=conn,
    )


async def insert_personalia_depr_tx(
    conn: Any,
    *,
    process_id: int,
    asset_id: int,
    branch_code: str,
    depr_date: date,
    depr_sequence: int,
    amount: Decimal,
    description: str,
    depr_cost_account: str,
    depr_account: str,
    maker_user_id: str,
    approver_user_id: str,
) -> tuple[int, str]:
    tx_id = int(await _fetch_val("SELECT nextval('personalia.seq_transaction')", conn=conn))
    tx_item_id = int(await _fetch_val("SELECT nextval('personalia.seq_transactionitem')", conn=conn))
    tx_no = f"{depr_date.year}{depr_date.month}.{branch_code}.{tx_id:07d}"
    now_naive = datetime.utcnow()

    await _execute(
        """
        INSERT INTO personalia.transaction (
            transactionid, transactiondate, inputdate, editdate, inputuser, edituser,
            transactiontype, transactionno, description, referencenumber, branchcode,
            core_transactionid, authuser, authdate
        )
        VALUES ($1, $2, $3, $3, $4, $4, 'A', $5, $6, $5, $7, NULL, $8, $3)
        """,
        tx_id,
        depr_date,
        now_naive,
        maker_user_id[:30],
        tx_no[:30],
        description[:200],
        branch_code,
        approver_user_id[:50],
        conn=conn,
    )
    await _execute(
        """
        INSERT INTO personalia.assettransaction (transactionid, assettranstype, processid)
        VALUES ($1, 'D', $2)
        """,
        tx_id,
        process_id,
        conn=conn,
    )
    await _execute(
        """
        INSERT INTO personalia.transactionitem (
            transactionitemid, transactionitemtype, branchcode, description, transactionid, amount
        )
        VALUES ($1, 'A', $2, $3, $4, $5)
        """,
        tx_item_id,
        branch_code,
        description[:200],
        tx_id,
        amount,
        conn=conn,
    )
    await _execute(
        """
        INSERT INTO personalia.assettransactionitem (
            transactionitemid, deprassetid, assettransitemtype,
            deprcostaccount, depraccount, deprperiode, deprsequence
        )
        VALUES ($1, $2, 'D', $3, $4, $5, $6)
        """,
        tx_item_id,
        asset_id,
        depr_cost_account[:20],
        depr_account[:20],
        depr_date,
        depr_sequence,
        conn=conn,
    )
    return tx_id, tx_no


async def set_personalia_core_tx_id(conn: Any, personalia_tx_id: int, core_tx_id: int) -> None:
    await _execute(
        """
        UPDATE personalia.transaction
        SET core_transactionid = $2
        WHERE transactionid = $1
        """,
        personalia_tx_id,
        core_tx_id,
        conn=conn,
    )


async def list_depreciation_logs(
    *,
    branch_code: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[dict], int]:
    params: list[Any] = []
    branch_filter = ''
    if branch_code:
        params.append(branch_code)
        branch_filter = (
            "WHERE EXISTS ("
            "  SELECT 1 FROM personalia.assettransaction atx "
            "  JOIN personalia.transaction pt ON pt.transactionid = atx.transactionid "
            f"  WHERE atx.processid = l.processid AND pt.branchcode = ${len(params)}"
            ")"
        )

    total_row = await _fetch_one(
        f"SELECT COUNT(*) AS cnt FROM personalia.depreciationprocesslog l {branch_filter}",
        *params,
    )
    total = int(total_row['cnt']) if total_row else 0

    offset = (page - 1) * page_size
    limit_idx = len(params) + 1
    offset_idx = len(params) + 2

    pt_branch_join = f"AND pt.branchcode = ${1}" if branch_code else ""
    rows = await _fetch_all(
        f"""
        SELECT
            l.processid AS process_id,
            CAST(CAST(l.processdate AS DATE) AS VARCHAR) AS process_date,
            CAST(l.processtime AS VARCHAR) AS process_time,
            l.userid AS user_id,
            COUNT(DISTINCT pt.transactionid) AS total_transactions,
            CAST(COALESCE(SUM(ti.amount), 0) AS FLOAT8) AS total_amount
        FROM personalia.depreciationprocesslog l
        LEFT JOIN personalia.assettransaction atx ON atx.processid = l.processid AND atx.assettranstype = 'D'
        LEFT JOIN personalia.transaction pt ON pt.transactionid = atx.transactionid {pt_branch_join}
        LEFT JOIN personalia.transactionitem ti ON ti.transactionid = pt.transactionid
        {branch_filter}
        GROUP BY l.processid, l.processdate, l.processtime, l.userid
        ORDER BY l.processid DESC
        LIMIT ${limit_idx} OFFSET ${offset_idx}
        """,
        *params,
        page_size,
        offset,
    )
    return rows, total
