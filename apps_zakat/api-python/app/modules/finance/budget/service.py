from __future__ import annotations

from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Any, AsyncIterator, Optional

from fastapi import HTTPException

from app.modules.finance.budget.schema import (
    BudgetCodeSearchRow,
    BudgetDetailResponse,
    BudgetEditRequest,
    BudgetImportRow,
    BudgetImportRequest,
    BudgetItemRow,
    BudgetListResponse,
    BudgetMasterItemRow,
    BudgetMasterItemRequest,
    BudgetMasterPeriodRow,
    BudgetNewRequest,
    BudgetOwnerItem,
    BudgetOwnerSummaryResponse,
    BudgetOwnerSummaryRow,
    BudgetPeriodItem,
    BudgetReviseRequest,
    BudgetRow,
    BudgetTransactionListResponse,
    BudgetTransactionRow,
    Pagination,
)
from app.modules.finance.budget.parse import PreviewRow, parse_workbook_async, validate_rows
from app.shared.db import execute, fetch_all, fetch_one, get_pool, transaction
from app.shared.scope import add_branch_filter
from app.shared.errors import safe_error


# ── Lookups ───────────────────────────────────────────────────────────────────

async def get_budget_owners(include_parent: bool = False) -> list[BudgetOwnerItem]:
    """Get list of budget owners (leaf owners with is_detail='T')."""
    if include_parent:
        cond = ""
    else:
        cond = "WHERE is_detail = 'T' AND status = 'A'"

    rows = await fetch_all(
        f"""
        SELECT ownerid, ownercode, ownername, level, is_detail, parentownerid, status
        FROM transaction.budgetowner
        {cond}
        ORDER BY ownercode
        """
    )
    return [
        BudgetOwnerItem(
            owner_id=r["ownerid"],
            owner_code=r["ownercode"],
            owner_name=r["ownername"],
            level=r["level"],
            is_detail=r["is_detail"],
            parent_owner_id=r["parentownerid"],
            status=r["status"],
        )
        for r in rows
    ]


async def get_budget_periods() -> list[BudgetPeriodItem]:
    """Get list of budget periods (year root only: parentperiodid IS NULL)."""
    rows = await fetch_all(
        """
        SELECT periodid, periodvalue, isopen, parentperiodid
        FROM transaction.budgetperiod
        WHERE parentperiodid IS NULL
        ORDER BY periodvalue DESC
        """
    )
    return [
        BudgetPeriodItem(
            period_id=r["periodid"],
            period_value=r["periodvalue"],
            is_open=r["isopen"],
            parent_period_id=r["parentperiodid"],
        )
        for r in rows
    ]


async def get_budget_periods_for_owner(owner_id: int, branch_code: str) -> list[BudgetPeriodItem]:
    """Get periods that have budgets for a specific owner."""
    if branch_code:
        rows = await fetch_all(
            """
            SELECT DISTINCT bp.periodid, bp.periodvalue, bp.isopen, bp.parentperiodid
            FROM transaction.budgetperiod bp
            WHERE bp.parentperiodid IS NULL
              AND EXISTS (SELECT 1 FROM transaction.budget b
                          WHERE b.periodid = bp.periodid
                            AND b.ownerid = $1
                            AND b.branchcode = $2
                            AND b.budgettype = 'Y')
            ORDER BY bp.periodvalue DESC
            """,
            owner_id,
            branch_code,
        )
    else:
        rows = await fetch_all(
            """
            SELECT DISTINCT bp.periodid, bp.periodvalue, bp.isopen, bp.parentperiodid
            FROM transaction.budgetperiod bp
            WHERE bp.parentperiodid IS NULL
              AND EXISTS (SELECT 1 FROM transaction.budget b
                          WHERE b.periodid = bp.periodid
                            AND b.ownerid = $1
                            AND b.budgettype = 'Y')
            ORDER BY bp.periodvalue DESC
            """,
            owner_id,
        )
    return [
        BudgetPeriodItem(
            period_id=r["periodid"],
            period_value=r["periodvalue"],
            is_open=r["isopen"],
            parent_period_id=r["parentperiodid"],
        )
        for r in rows
    ]


# ── List ───────────────────────────────────────────────────────────────────────

async def list_budgets(
    page: int = 1,
    limit: int = 25,
    owner_id: Optional[int] = None,
    period_id: Optional[int] = None,
    branch_code: Optional[str] = None,
) -> BudgetListResponse:
    """List budgets with pagination."""
    page = max(1, page)
    limit = max(1, min(100, limit))

    conds = ["b.budgettype = 'Y'", "b.isdetail = 'F'"]
    params: list = []

    if owner_id is not None:
        params.append(owner_id)
        conds.append(f"b.ownerid = ${len(params)}")

    if period_id is not None:
        params.append(period_id)
        conds.append(f"b.periodid = ${len(params)}")

    if branch_code:
        params.append(branch_code)
        conds.append(f"b.branchcode = ${len(params)}")

    where_clause = "WHERE " + " AND ".join(conds)

    total_row = await fetch_one(
        f"SELECT CAST(COUNT(*) AS INTEGER) AS c FROM transaction.budget b {where_clause}",
        *params,
    )
    total = int((total_row or {}).get("c", 0))

    p_limit = len(params) + 1
    p_offset = len(params) + 2

    rows = await fetch_all(
        f"""
        SELECT
            b.budgetid,
            b.budgetcode,
            b.ownerid,
            bo.ownername,
            b.periodid,
            bp.periodvalue,
            b.itemid,
            bi.budgetitemcode,
            COALESCE(NULLIF(bi.budgetitemdescription, ''), bi_parent.budgetitemdescription) AS item_name,
            bi_parent.budgetitemdescription AS item_group,
            CAST(b.amount AS DECIMAL) AS amount,
            CAST(COALESCE(b.realization, 0) AS DECIMAL) AS realization,
            b.currencycode,
            b.branchcode,
            b.budgettype,
            b.isdetail,
            EXISTS (
                SELECT 1 FROM otorisasi.submission s
                WHERE s.entity_type IN ('budget_update', 'budget_delete')
                  AND s.status IN ('PENDING', 'PROCESSING')
                  AND s.payload->>'budget_id' = CAST(b.budgetid AS TEXT)
            ) AS on_hold
        FROM transaction.budget b
        LEFT JOIN transaction.budgetowner bo ON b.ownerid = bo.ownerid
        LEFT JOIN transaction.budgetperiod bp ON b.periodid = bp.periodid
        LEFT JOIN transaction.budgetitem bi ON b.itemid = bi.itemid AND bi.is_detail = 'T'
        LEFT JOIN transaction.budgetitem bi_parent ON bi_parent.itemid = bi.parentitemid AND bi_parent.is_detail = 'F'
        {where_clause}
        ORDER BY b.budgetid DESC
        LIMIT ${p_limit} OFFSET ${p_offset}
        """,
        *(params + [limit, (page - 1) * limit]),
    )

    total_pages = (total + limit - 1) // limit if total else 0

    budget_rows = [
        BudgetRow(
            budget_id=r["budgetid"],
            budget_code=r["budgetcode"],
            owner_id=r["ownerid"],
            owner_name=r["ownername"],
            period_id=r["periodid"],
            period_value=r["periodvalue"],
            item_id=r["itemid"],
            item_code=r["budgetitemcode"],
            item_name=r["item_name"],
            item_group=r["item_group"],
            amount=Decimal(str(r["amount"])) if r["amount"] else Decimal(0),
            realization=Decimal(str(r["realization"])) if r["realization"] else Decimal(0),
            currency_code=r["currencycode"] or "IDR",
            branch_code=r["branchcode"],
            budget_type=r["budgettype"],
            is_detail=r["isdetail"],
            on_hold=bool(r.get("on_hold")),
        )
        for r in rows
    ]

    return BudgetListResponse(
        rows=budget_rows,
        pagination=Pagination(
            page=page,
            limit=limit,
            total=total,
            total_pages=total_pages,
        ),
    )


# ── Summary per Owner ─────────────────────────────────────────────────────────

async def list_budget_items_for_export(period_id: int, branch_code: str = "") -> list[dict]:
    """Semua item anggaran (BudgetYear, header) satu tahun — untuk sheet Rincian export xlsx.

    Tanpa paginasi; filter cabang sama dengan ``get_budget_owner_summary``.
    """
    params: list = [period_id]
    branch_cond = ""
    if branch_code:
        params.append(branch_code)
        branch_cond = "AND b.branchcode = $2"
    rows = await fetch_all(
        f"""
        SELECT
            TRIM(bo.ownername) AS owner_name,
            b.budgetcode AS budget_code,
            bi_parent.budgetitemdescription AS item_group,
            COALESCE(NULLIF(bi.budgetitemdescription, ''), bi_parent.budgetitemdescription) AS item_name,
            CAST(b.amount AS DECIMAL) AS amount,
            CAST(COALESCE(b.realization, 0) AS DECIMAL) AS realization
        FROM transaction.budget b
        LEFT JOIN transaction.budgetowner bo ON bo.ownerid = b.ownerid
        LEFT JOIN transaction.budgetitem bi ON b.itemid = bi.itemid AND bi.is_detail = 'T'
        LEFT JOIN transaction.budgetitem bi_parent ON bi_parent.itemid = bi.parentitemid AND bi_parent.is_detail = 'F'
        WHERE b.budgettype = 'Y'
          AND b.isdetail = 'F'
          AND b.periodid = $1
          {branch_cond}
        ORDER BY TRIM(bo.ownername), b.budgetcode
        """,
        *params,
    )
    return [dict(r) for r in rows]


async def get_budget_owner_summary(period_id: int, branch_code: str = "") -> BudgetOwnerSummaryResponse:
    """Summary anggaran per pemilik untuk satu tahun."""
    period = await fetch_one(
        "SELECT periodid, periodvalue FROM transaction.budgetperiod WHERE periodid = $1",
        period_id,
    )
    if branch_code:
        rows = await fetch_all(
            """
            SELECT
                bo.ownerid AS owner_id,
                bo.ownername AS owner_name,
                CAST(SUM(b.amount) AS DECIMAL) AS total_budget,
                CAST(SUM(COALESCE(b.realization, 0)) AS DECIMAL) AS total_realization
            FROM transaction.budget b
            JOIN transaction.budgetowner bo ON bo.ownerid = b.ownerid
            WHERE b.budgettype = 'Y'
              AND b.isdetail = 'F'
              AND b.periodid = $1
              AND b.branchcode = $2
            GROUP BY bo.ownerid, bo.ownername
            ORDER BY bo.ownername
            """,
            period_id,
            branch_code,
        )
    else:
        rows = await fetch_all(
            """
            SELECT
                bo.ownerid AS owner_id,
                bo.ownername AS owner_name,
                CAST(SUM(b.amount) AS DECIMAL) AS total_budget,
                CAST(SUM(COALESCE(b.realization, 0)) AS DECIMAL) AS total_realization
            FROM transaction.budget b
            JOIN transaction.budgetowner bo ON bo.ownerid = b.ownerid
            WHERE b.budgettype = 'Y'
              AND b.isdetail = 'F'
              AND b.periodid = $1
            GROUP BY bo.ownerid, bo.ownername
            ORDER BY bo.ownername
            """,
            period_id,
        )
    return BudgetOwnerSummaryResponse(
        period_id=period_id,
        period_value=period["periodvalue"] if period else 0,
        rows=[
            BudgetOwnerSummaryRow(
                owner_id=r["owner_id"],
                owner_name=r["owner_name"],
                total_budget=r["total_budget"],
                total_realization=r["total_realization"],
                remaining=r["total_budget"] - r["total_realization"],
            )
            for r in rows
        ],
    )


# ── Detail ────────────────────────────────────────────────────────────────────

async def budget_in_scope(budget_id: int, scope_branch: str | None) -> bool:
    """True bila budget ada dan (tanpa scope ATAU branchcode = scope_branch)."""
    sql, params = add_branch_filter(
        "SELECT 1 FROM transaction.budget b WHERE b.budgetid = $1",
        [budget_id],
        "b.branchcode",
        scope_branch,
    )
    return await fetch_one(sql, *params) is not None


async def budgets_in_scope(budget_ids: list[int], scope_branch: str | None) -> bool:
    """True bila SEMUA budget_id ada dan (tanpa scope ATAU branchcode = scope_branch).

    Dipakai endpoint tulis yang menerima daftar ID di body (`/revise`): satu ID saja yang
    tidak ada / milik cabang lain → False (router → 404, tidak ada yang ditulis).
    """
    ids = sorted({int(i) for i in budget_ids})
    if not ids:
        return True
    sql, params = add_branch_filter(
        "SELECT COUNT(*) AS c FROM transaction.budget b WHERE b.budgetid = ANY(CAST($1 AS BIGINT[]))",
        [ids],
        "b.branchcode",
        scope_branch,
    )
    row = await fetch_one(sql, *params)
    return int((row or {}).get("c") or 0) == len(ids)


async def budget_item_in_scope(item_id: int, scope_branch: str | None) -> bool:
    """True bila budget item ada dan (tanpa scope ATAU milik scope_branch ATAU global).

    Item dengan `branchcode` NULL/kosong = master global (di DB dev seluruh item NULL),
    jadi tetap boleh diakses user single-branch; item milik cabang lain → False (404).
    """
    if not scope_branch:
        return await fetch_one(
            "SELECT 1 FROM transaction.budgetitem bi WHERE bi.itemid = $1", item_id
        ) is not None
    return await fetch_one(
        """SELECT 1 FROM transaction.budgetitem bi
           WHERE bi.itemid = $1
             AND (COALESCE(bi.branchcode, '') = '' OR bi.branchcode = $2)""",
        item_id,
        scope_branch,
    ) is not None


async def get_budget_detail(
    budget_id: int, scope_branch: str | None = None
) -> Optional[BudgetDetailResponse]:
    """Get budget detail with all related items (`scope_branch` → cabang lain = None)."""
    budget_sql, budget_params = add_branch_filter(
        """
        SELECT
            b.budgetid,
            b.budgetcode,
            b.ownerid,
            bo.ownername,
            b.periodid,
            bp.periodvalue,
            CAST(b.amount AS DECIMAL) AS amount,
            CAST(COALESCE(b.realization, 0) AS DECIMAL) AS realization,
            b.currencycode,
            b.branchcode,
            b.budgettype,
            b.isdetail
        FROM transaction.budget b
        LEFT JOIN transaction.budgetowner bo ON b.ownerid = bo.ownerid
        LEFT JOIN transaction.budgetperiod bp ON b.periodid = bp.periodid
        WHERE b.budgetid = $1 AND b.budgettype = 'Y' AND b.isdetail = 'F'
        """,
        [budget_id],
        "b.branchcode",
        scope_branch,
    )
    budget_row = await fetch_one(budget_sql, *budget_params)

    if not budget_row:
        return None

    items_rows = await fetch_all(
        """
        SELECT
            bi.itemid,
            bi.budgetitemcode,
            bi.budgetitemdescription,
            bi.level,
            bi.parentitemid,
            bi.is_detail,
            CAST(COALESCE(sum_of_items.total_amount, 0) AS DECIMAL) AS amount
        FROM transaction.budgetitem bi
        LEFT JOIN (
            -- transaction.budget tidak punya kolom parentitemid, dan derived table
            -- tidak boleh merujuk `bi` (bukan LATERAL) → dulu 500. Jumlahkan per itemid.
            SELECT b2.itemid, SUM(CAST(b2.amount AS DECIMAL)) AS total_amount
            FROM transaction.budget b2
            WHERE b2.budgetid = $1
            GROUP BY b2.itemid
        ) sum_of_items ON bi.itemid = sum_of_items.itemid
        WHERE EXISTS (SELECT 1 FROM transaction.budget WHERE itemid = bi.itemid AND budgetid = $1)
        ORDER BY bi.itemid
        """,
        budget_id,
    )

    items = [
        BudgetItemRow(
            item_id=r["itemid"],
            budget_id=budget_id,
            item_code=r["budgetitemcode"],
            item_name=r["budgetitemdescription"],
            level=r["level"],
            parent_item_id=r["parentitemid"],
            amount=Decimal(str(r["amount"])) if r["amount"] else None,
            is_detail=r["is_detail"],
        )
        for r in items_rows
    ]

    return BudgetDetailResponse(
        budget_id=budget_row["budgetid"],
        budget_code=budget_row["budgetcode"],
        owner_id=budget_row["ownerid"],
        owner_name=budget_row["ownername"],
        period_id=budget_row["periodid"],
        period_value=budget_row["periodvalue"],
        amount=Decimal(str(budget_row["amount"])) if budget_row["amount"] else Decimal(0),
        realization=Decimal(str(budget_row["realization"])) if budget_row["realization"] else Decimal(0),
        currency_code=budget_row["currencycode"] or "IDR",
        branch_code=budget_row["branchcode"],
        budget_type=budget_row["budgettype"],
        is_detail=budget_row["isdetail"],
        items=items,
    )


# ── Create ────────────────────────────────────────────────────────────────────

async def create_budget(
    data: BudgetNewRequest,
    branch_code: str,
    user_id: str,
) -> dict:
    """Create new budget (via otorisasi submission)."""
    async with transaction() as conn:
        # Check duplicate budget code
        existing = await fetch_one(
            """
            SELECT COUNT(*) AS c FROM transaction.budget
            WHERE budgettype = 'Y' AND periodid = $1 AND ownerid = $2
              AND branchcode = $3 AND LOWER(budgetcode) = LOWER($4)
            """,
            data.period_id,
            data.owner_id,
            branch_code,
            data.budget_code,
            conn=conn,
        )
        if existing and int(existing.get("c", 0)) > 0:
            raise ValueError(f"Budget code '{data.budget_code}' already exists for this owner/period/branch")

        # Create BudgetItem level-1 (group/category, is_detail='F')
        item_group_row = await fetch_one(
            """
            INSERT INTO transaction.budgetitem
                (budgetitemcode, budgetitemdescription, level, is_detail, ownerid, branchcode)
            VALUES ($1, $2, $3, $4, $5, $6)
            RETURNING itemid
            """,
            f"GRP_{data.budget_code}",
            data.item_group,
            1,
            "F",
            data.owner_id,
            branch_code,
            conn=conn,
        )
        item_group_id = int(item_group_row["itemid"])

        # Create BudgetItem level-2 (detail, is_detail='T')
        item_detail_row = await fetch_one(
            """
            INSERT INTO transaction.budgetitem
                (budgetitemcode, budgetitemdescription, level, is_detail, parentitemid, ownerid, branchcode)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            RETURNING itemid
            """,
            f"{data.budget_code}",
            data.item_name,
            2,
            "T",
            item_group_id,
            data.owner_id,
            branch_code,
            conn=conn,
        )
        item_detail_id = int(item_detail_row["itemid"])

        # Create Budget record
        budget_row = await fetch_one(
            """
            INSERT INTO transaction.budget
                (periodid, ownerid, budgetcode, itemid, itemcode, itemname,
                 currencycode, amount, realization, branchcode, budgettype, isdetail)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
            RETURNING budgetid
            """,
            data.period_id,
            data.owner_id,
            data.budget_code,
            item_detail_id,
            "",
            data.item_name,
            "IDR",
            float(data.amount),
            0.0,
            branch_code,
            "Y",
            "F",
            conn=conn,
        )
        budget_id = int(budget_row["budgetid"])

    return {
        "budget_id": budget_id,
        "budget_code": data.budget_code,
    }


# ── Edit ───────────────────────────────────────────────────────────────────────

async def edit_budget(
    budget_id: int,
    budget_code: str,
    item_group: str,
    item_name: str,
    amount: Decimal,
    user_id: str,
    *,
    branch_code: str | None = None,
) -> dict:
    """Edit anggaran tahunan (dispatcher otorisasi `budget_update`, TRANS037).

    `branch_code` terisi → budget WAJIB milik cabang tsb (cabang submission), selain itu
    ValueError (tidak ada yang ditulis). Kode budget baru tidak boleh bentrok dengan budget
    lain di periode + pemilik + cabang yang sama."""
    async with transaction() as conn:
        sql, params = add_branch_filter(
            "SELECT itemid, periodid, ownerid, branchcode FROM transaction.budget "
            "WHERE budgetid = $1 AND budgettype = 'Y'",
            [budget_id],
            "branchcode",
            branch_code,
        )
        budget_row = await fetch_one(sql + " FOR UPDATE", *params, conn=conn)
        if not budget_row:
            raise ValueError(f"Budget {budget_id} not found")

        dup = await fetch_one(
            """
            SELECT COUNT(*) AS c FROM transaction.budget
            WHERE budgettype = 'Y' AND periodid = $1 AND ownerid = $2
              AND branchcode = $3 AND LOWER(budgetcode) = LOWER($4) AND budgetid <> $5
            """,
            budget_row.get("periodid"),
            budget_row.get("ownerid"),
            budget_row.get("branchcode") or branch_code or "",
            budget_code,
            budget_id,
            conn=conn,
        )
        if dup and int(dup.get("c", 0)) > 0:
            raise ValueError(f"Budget code '{budget_code}' already exists for this owner/period/branch")

        item_id = budget_row["itemid"]

        # Update budget
        await execute(
            """
            UPDATE transaction.budget
            SET budgetcode = $1, itemname = $2, amount = $3
            WHERE budgetid = $4
            """,
            budget_code,
            item_name,
            float(amount),
            budget_id,
            conn=conn,
        )

        # Update detail item (level=2)
        await execute(
            """
            UPDATE transaction.budgetitem
            SET budgetitemdescription = $1
            WHERE itemid = $2 AND level = 2
            """,
            item_name,
            item_id,
            conn=conn,
        )

        # Update parent item (level=1)
        parent_row = await fetch_one(
            "SELECT parentitemid FROM transaction.budgetitem WHERE itemid = $1",
            item_id,
            conn=conn,
        )
        if parent_row and parent_row["parentitemid"]:
            await execute(
                """
                UPDATE transaction.budgetitem
                SET budgetitemdescription = $1
                WHERE itemid = $2 AND level = 1
                """,
                item_group,
                parent_row["parentitemid"],
                conn=conn,
            )

        return {"budget_id": budget_id}


# ── Delete ────────────────────────────────────────────────────────────────────

_HAS_REALIZATION_MSG = "Anggaran sudah memiliki realisasi/transaksi sehingga tidak dapat dihapus"


async def _has_realization(budget_id: int, realization: Any, conn: Any = None) -> bool:
    """True bila budget (atau anak bulanannya) punya realisasi / baris budgettransaction."""
    try:
        if realization is not None and Decimal(str(realization)) != 0:
            return True
    except Exception:  # noqa: BLE001 — nilai aneh → anggap ada realisasi (fail-closed)
        return True
    row = await fetch_one(
        """
        SELECT COUNT(*) AS c FROM transaction.budgettransaction bt
        WHERE bt.budgetid = $1
           OR bt.budgetid IN (SELECT b2.budgetid FROM transaction.budget b2 WHERE b2.parentbudgetid = $1)
        """,
        budget_id,
        conn=conn,
    )
    return int((row or {}).get("c") or 0) > 0


async def delete_budget(budget_id: int, *, branch_code: str) -> None:
    """Hapus anggaran tahunan + anak bulanannya (dispatcher otorisasi `budget_delete`).

    Satu transaksi: baris budget dikunci `FOR UPDATE` dengan `branchcode = <cabang
    submission>` (budget cabang lain / sudah terhapus → ValueError, tidak ada yang ditulis),
    lalu divalidasi ulang: budget yang sudah punya realisasi/transaksi ditolak."""
    if not branch_code:
        raise ValueError("Submission hapus anggaran tanpa cabang")
    async with transaction() as conn:
        row = await fetch_one(
            "SELECT budgetid, realization FROM transaction.budget "
            "WHERE budgetid = $1 AND budgettype = 'Y' AND branchcode = $2 FOR UPDATE",
            budget_id,
            branch_code,
            conn=conn,
        )
        if not row:
            raise ValueError(f"Budget {budget_id} not found")
        if await _has_realization(budget_id, row.get("realization"), conn=conn):
            raise ValueError(_HAS_REALIZATION_MSG)
        # Anak (bulanan) dulu, lalu budget utama — sama dengan legacy fBudgetEditList.DeleteBudget.
        await execute("DELETE FROM transaction.budget WHERE parentbudgetid = $1", budget_id, conn=conn)
        await execute(
            "DELETE FROM transaction.budget WHERE budgetid = $1 AND branchcode = $2",
            budget_id,
            branch_code,
            conn=conn,
        )


# ── Revise ────────────────────────────────────────────────────────────────────

async def revise_budget(
    data: BudgetReviseRequest,
    user_id: str,
) -> dict:
    """Revise budget amounts (direct commit, no otorisasi).

    Baris budget dikunci `FOR UPDATE` lalu dicek hold: budget yang punya perubahan
    (`budget_update` / `budget_delete`) menunggu otorisasi → `BudgetOnHoldError` (409) untuk
    SELURUH batch (tidak ada revisi yang ditulis)."""
    revised_count = 0

    async with transaction() as conn:
        ids = sorted({int(i.budget_id) for i in data.items})
        locked = await _lock_budgets(conn, ids)
        held = await _pending_holds(conn, ids)
        if held:
            codes = {int(r["budgetid"]): r.get("budgetcode") for r in locked}
            raise BudgetOnHoldError([(bid, codes.get(bid)) for bid in sorted(held)])

        for item in data.items:
            # Create revision record
            rev_row = await fetch_one(
                """
                INSERT INTO transaction.budgetrevision (budgetid, amount, userid)
                VALUES ($1, $2, $3)
                RETURNING revisionid
                """,
                item.budget_id,
                float(item.amount),
                user_id,
                conn=conn,
            )
            revision_id = int(rev_row["revisionid"]) if rev_row else None

            # Update budget with new amount and revision ID
            await execute(
                """
                UPDATE transaction.budget
                SET amount = $1, revisionid = $2
                WHERE budgetid = $3
                """,
                float(item.amount),
                revision_id,
                item.budget_id,
                conn=conn,
            )
            revised_count += 1

    return {"revised_count": revised_count}


# ── Import ────────────────────────────────────────────────────────────────────

async def import_budgets(
    data: BudgetImportRequest,
    branch_code: str,
    user_id: str,
) -> dict:
    """Import budgets from Excel rows (via otorisasi submission)."""
    imported_count = 0
    errors: list[dict] = []

    # Keputusan 2026-12-04: all-or-nothing — satu baris error → seluruh file batal.
    # Satu transaksi luar untuk seluruh file; tiap baris di SAVEPOINT sendiri agar validasi
    # tetap berlanjut dan SEMUA baris bermasalah dilaporkan sekaligus. Bila ada error apa pun,
    # transaksi luar di-rollback (tidak ada data yang masuk).
    async with get_pool().acquire() as conn:
        try:
            async with conn.transaction():
                for row in data.rows:
                    try:
                        async with conn.transaction():
                            # Look up owner by code
                            owner_row = await fetch_one(
                                "SELECT ownerid FROM transaction.budgetowner WHERE ownercode = $1 AND is_detail = 'T'",
                                row.owner_code,
                                conn=conn,
                            )
                            if not owner_row:
                                errors.append(
                                    {
                                        "row": row.row_number,
                                        "error": f"Owner code '{row.owner_code}' not found or not detail",
                                    }
                                )
                                continue

                            owner_id = owner_row["ownerid"]

                            # Check duplicate
                            dup_row = await fetch_one(
                                """
                                SELECT COUNT(*) AS c FROM transaction.budget
                                WHERE budgettype = 'Y' AND periodid = $1 AND ownerid = $2
                                  AND branchcode = $3 AND LOWER(budgetcode) = LOWER($4)
                                """,
                                data.period_id,
                                owner_id,
                                branch_code,
                                row.budget_code,
                                conn=conn,
                            )
                            if dup_row and int(dup_row.get("c", 0)) > 0:
                                errors.append(
                                    {
                                        "row": row.row_number,
                                        "error": f"Budget code '{row.budget_code}' already exists",
                                    }
                                )
                                continue

                            # Create BudgetItem level-1
                            item_group_row = await fetch_one(
                                """
                                INSERT INTO transaction.budgetitem
                                    (budgetitemcode, budgetitemdescription, level, is_detail, ownerid, branchcode)
                                VALUES ($1, $2, $3, $4, $5, $6)
                                RETURNING itemid
                                """,
                                f"GRP_{row.budget_code}",
                                row.item_group,
                                1,
                                "F",
                                owner_id,
                                branch_code,
                                conn=conn,
                            )
                            item_group_id = int(item_group_row["itemid"])

                            # Create BudgetItem level-2
                            item_detail_row = await fetch_one(
                                """
                                INSERT INTO transaction.budgetitem
                                    (budgetitemcode, budgetitemdescription, level, is_detail, parentitemid, ownerid, branchcode)
                                VALUES ($1, $2, $3, $4, $5, $6, $7)
                                RETURNING itemid
                                """,
                                f"{row.budget_code}",
                                row.item_name,
                                2,
                                "T",
                                item_group_id,
                                owner_id,
                                branch_code,
                                conn=conn,
                            )
                            item_detail_id = int(item_detail_row["itemid"])

                            # Create Budget
                            await fetch_one(
                                """
                                INSERT INTO transaction.budget
                                    (periodid, ownerid, budgetcode, itemid, itemcode, itemname,
                                     currencycode, amount, realization, branchcode, budgettype, isdetail)
                                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
                                RETURNING budgetid
                                """,
                                data.period_id,
                                owner_id,
                                row.budget_code,
                                item_detail_id,
                                "",
                                row.item_name,
                                "IDR",
                                float(row.amount),
                                0.0,
                                branch_code,
                                "Y",
                                "F",
                                conn=conn,
                            )
                            imported_count += 1

                    except Exception as e:
                        errors.append(
                            {
                                "row": row.row_number,
                                "error": safe_error(e),
                            }
                        )
                if errors:
                    raise _ImportRolledBack()
        except _ImportRolledBack:
            imported_count = 0

    return {
        "imported_count": imported_count,
        "errors": errors,
        "rolled_back": bool(errors),
    }


class _ImportRolledBack(Exception):
    """Sinyal internal: ada baris error → rollback seluruh import (all-or-nothing)."""


# ── Import: preview + submit (maker-checker `budget_import`) ──────────────────

IMPORT_ENTITY_TYPE = "budget_import"


class ImportValidationError(ValueError):
    """Ada baris tidak valid saat submit — tidak ada submission yang dibuat."""

    def __init__(self, message: str, errors: list[dict]):
        super().__init__(message)
        self.errors = errors


async def _validate_period(period_id: int) -> tuple[int | None, str | None]:
    """(period_value, pesan_error). Hanya tahun anggaran (root) yang terbuka."""
    row = await fetch_one(
        "SELECT periodvalue, isopen FROM transaction.budgetperiod "
        "WHERE periodid = $1 AND parentperiodid IS NULL",
        period_id,
    )
    if not row:
        return None, "Tahun anggaran tidak ditemukan"
    if (row.get("isopen") or "") != "T":
        return None, f"Tahun anggaran {row['periodvalue']} sudah ditutup"
    return int(row["periodvalue"]), None


async def validate_import_rows_db(
    period_id: int, rows: list[PreviewRow], branch_code: str
) -> list[PreviewRow]:
    """Validasi ke DB (read-only): kode pemilik detail ada, kode budget belum dipakai
    (periode + pemilik + cabang). Aturan SAMA dengan `import_budgets` (dispatcher)."""
    owner_codes = sorted({r.owner_code for r in rows if r.owner_code})
    owners: dict[str, int] = {}
    if owner_codes:
        found = await fetch_all(
            "SELECT ownercode, ownerid FROM transaction.budgetowner "
            "WHERE ownercode = ANY($1::varchar[]) AND is_detail = 'T'",
            owner_codes,
        )
        owners = {r["ownercode"]: int(r["ownerid"]) for r in found}

    existing: set[tuple[int, str]] = set()
    codes = sorted({r.budget_code.lower() for r in rows if r.budget_code})
    if owners and codes:
        dup = await fetch_all(
            """
            SELECT ownerid, LOWER(budgetcode) AS code FROM transaction.budget
            WHERE budgettype = 'Y' AND periodid = $1 AND branchcode = $2
              AND ownerid = ANY($3::int[]) AND LOWER(budgetcode) = ANY($4::varchar[])
            """,
            period_id,
            branch_code,
            sorted(set(owners.values())),
            codes,
        )
        existing = {(int(r["ownerid"]), r["code"]) for r in dup}

    for row in rows:
        if not row.owner_code:
            continue
        owner_id = owners.get(row.owner_code)
        if owner_id is None:
            row.errors.append(
                f"Kode Pemilik '{row.owner_code}' tidak ditemukan atau bukan pemilik level detail"
            )
        elif row.budget_code and (owner_id, row.budget_code.lower()) in existing:
            row.errors.append(f"Kode Budget '{row.budget_code}' sudah ada di tahun anggaran ini")
    return rows


def _summary(period_id: int, period_value: int | None, rows: list[PreviewRow]) -> dict:
    invalid = [r for r in rows if r.errors]
    return {
        "period_id": period_id,
        "period_value": period_value,
        "rows": [r.model_dump(mode="json") for r in rows],
        "total_rows": len(rows),
        "valid_rows": len(rows) - len(invalid),
        "error_rows": len(invalid),
        "total_amount": str(sum((r.amount or Decimal(0)) for r in rows if not r.errors)),
    }


async def preview_import(filename: str, data: bytes, period_id: int, branch_code: str) -> dict:
    """Parse Excel + validasi per baris (file + DB). TIDAK menulis apa pun.

    ValueError = kesalahan tingkat file/periode (router → 400/422)."""
    period_value, period_err = await _validate_period(period_id)
    if period_err:
        raise ValueError(period_err)
    rows = await parse_workbook_async(filename, data)
    await validate_import_rows_db(period_id, rows, branch_code)
    return _summary(period_id, period_value, rows)


async def submit_import(data: BudgetImportRequest, branch_code: str, user_id: str) -> dict:
    """Validasi ulang baris (jangan percaya hasil preview di client) lalu buat submission
    otorisasi `budget_import` (maker-checker). Data anggaran baru ditulis oleh dispatcher
    `import_from_payload` setelah disetujui supervisor."""
    if not data.rows:
        raise ValueError("Tidak ada baris anggaran untuk disimpan")
    period_value, period_err = await _validate_period(data.period_id)
    if period_err:
        raise ValueError(period_err)
    rows = [
        PreviewRow(
            row_number=r.row_number,
            owner_code=r.owner_code.strip(),
            item_group=r.item_group.strip(),
            item_name=r.item_name.strip(),
            budget_code=r.budget_code.strip(),
            amount=r.amount,
        )
        for r in data.rows
    ]
    for r in rows:
        if r.amount is None or r.amount <= 0:
            r.errors.append("Nilai Anggaran harus lebih dari 0")
    validate_rows(rows)
    await validate_import_rows_db(data.period_id, rows, branch_code)
    errors = [{"row": r.row_number, "error": "; ".join(r.errors)} for r in rows if r.errors]
    if errors:
        raise ImportValidationError(f"{len(errors)} baris tidak valid — tidak ada data yang disimpan", errors)

    from app.modules.finance.monitoring.authorization import service as authorization_service

    total = sum((r.amount for r in rows), Decimal(0))
    payload = {
        "period_id": data.period_id,
        "period_value": period_value,
        "total_rows": len(rows),
        "total_amount": str(total),
        "rows": [
            {
                "row_number": r.row_number,
                "owner_code": r.owner_code,
                "item_group": r.item_group,
                "item_name": r.item_name,
                "budget_code": r.budget_code,
                "amount": str(r.amount),
            }
            for r in rows
        ],
    }
    return await authorization_service.save_and_submit(
        entity_type=IMPORT_ENTITY_TYPE,
        module="keuangan",
        payload=payload,
        user_id=user_id,
        branch_code=branch_code,
    )


async def import_from_payload(payload: dict, user_id: str, branch_code: str) -> None:
    """Dispatcher otorisasi `budget_import`: jalankan `import_budgets` (all-or-nothing).

    Ada baris gagal → raise → submission kembali PENDING + `dispatch_error`; karena seluruh
    file di-rollback, approve ulang aman (tidak ada posting ganda)."""
    req = BudgetImportRequest.model_validate(
        {"period_id": payload.get("period_id"), "rows": payload.get("rows") or []}
    )
    if not req.rows:
        raise ValueError("Payload import anggaran tanpa baris")
    result = await import_budgets(req, branch_code, user_id)
    if result["rolled_back"]:
        detail = "; ".join(f"baris {e['row']}: {e['error']}" for e in result["errors"][:5])
        raise ValueError(f"Import anggaran dibatalkan ({len(result['errors'])} baris gagal): {detail}")
    return None


# ── Anggaran tunggal: buat (TRANS038) & edit (TRANS037) lewat otorisasi ────────
# Tidak ada endpoint tulis langsung: submit → submission otorisasi (PENDING) →
# dispatcher `create_from_payload` / `update_from_payload` setelah disetujui supervisor.
# Dispatcher memvalidasi ULANG seluruh payload (payload submission bisa diubah lewat
# revisi submission REJECTED / save-and-submit generik) dan menegakkan cabang submission.

CREATE_ENTITY_TYPE = "budget"
UPDATE_ENTITY_TYPE = "budget_update"
DELETE_ENTITY_TYPE = "budget_delete"


# ── Hold: satu perubahan tertunda per budget ─────────────────────────────────
# Selama budget punya submission `budget_update` / `budget_delete` berstatus PENDING atau
# PROCESSING, revisi nominal langsung dan pengajuan perubahan baru untuk budget itu ditolak
# 409 BUDGET_ON_HOLD (keputusan user 2026-12-04). Cek berjalan di transaksi yang mengunci
# baris budget (`FOR UPDATE`) sehingga dua pengajuan bersamaan tidak lolos keduanya.

HOLD_ENTITY_TYPES = (UPDATE_ENTITY_TYPE, DELETE_ENTITY_TYPE)
HOLD_STATUSES = ("PENDING", "PROCESSING")


class BudgetOnHoldError(HTTPException):
    """409: budget punya perubahan yang menunggu otorisasi."""

    code = "BUDGET_ON_HOLD"

    def __init__(self, budgets: list[tuple[int, str | None]]):
        self.budget_ids = [int(b) for b, _ in budgets]
        labels = ", ".join(f"{code} (id {bid})" if code else f"id {bid}" for bid, code in budgets)
        super().__init__(
            409,
            f"Anggaran {labels} masih memiliki perubahan/penghapusan yang menunggu otorisasi. "
            "Selesaikan (setujui/tolak) di menu Otorisasi terlebih dahulu.",
        )


def payload_budget_id(payload: Any) -> int:
    """budget_id di payload WAJIB int murni (bukan bool/str) agar pencocokan hold
    (`payload->>'budget_id'`) tidak bisa dielakkan dengan '0123' / '5 '."""
    raw = payload.get("budget_id") if isinstance(payload, dict) else None
    if isinstance(raw, bool) or not isinstance(raw, int) or raw <= 0:
        raise ValueError("Payload anggaran tanpa budget_id yang valid")
    return raw


async def _lock_budgets(conn: Any, budget_ids: list[int], branch_code: str | None = None) -> list[dict]:
    """Kunci baris budget tahunan (urut id → tanpa deadlock antar-batch)."""
    sql, params = add_branch_filter(
        "SELECT budgetid, budgetcode, branchcode FROM transaction.budget "
        "WHERE budgetid = ANY(CAST($1 AS BIGINT[])) AND budgettype = 'Y'",
        [sorted({int(i) for i in budget_ids})],
        "branchcode",
        branch_code,
    )
    return await fetch_all(sql + " ORDER BY budgetid FOR UPDATE", *params, conn=conn)


async def _pending_holds(
    conn: Any, budget_ids: list[int], exclude_submission_id: int | None = None
) -> set[int]:
    """budget_id yang punya submission budget_update/budget_delete PENDING/PROCESSING."""
    if not budget_ids:
        return set()
    params: list = [list(HOLD_ENTITY_TYPES), list(HOLD_STATUSES), [str(int(i)) for i in budget_ids]]
    sql = (
        "SELECT DISTINCT s.payload->>'budget_id' AS budget_id FROM otorisasi.submission s "
        "WHERE s.entity_type = ANY(CAST($1 AS TEXT[])) AND s.status = ANY(CAST($2 AS TEXT[])) "
        "AND s.payload->>'budget_id' = ANY(CAST($3 AS TEXT[]))"
    )
    if exclude_submission_id is not None:
        params.append(int(exclude_submission_id))
        sql += f" AND s.id <> ${len(params)}"
    rows = await fetch_all(sql, *params, conn=conn)
    return {int(r["budget_id"]) for r in rows}


@asynccontextmanager
async def hold_guard(
    payload: dict, branch_code: str, exclude_submission_id: int | None = None
) -> AsyncIterator[None]:
    """Guard submit `budget_update` / `budget_delete` (dipasang otorisasi di SEMUA jalur
    submit: save-and-submit, submit DRAFT, revisi REJECTED).

    Mengunci baris budget milik cabang submission lalu menolak (409) bila sudah ada perubahan
    tertunda lain; kunci ditahan sampai blok (pembuatan submission → PENDING) selesai, jadi
    pengajuan kedua yang bersamaan menunggu lalu melihat submission pertama → 409."""
    try:
        budget_id = payload_budget_id(payload)
    except ValueError as e:
        raise HTTPException(422, safe_error(e))
    async with transaction() as conn:
        locked = await _lock_budgets(conn, [budget_id], branch_code or "")
        if not locked:
            raise HTTPException(422, f"Anggaran {budget_id} tidak ditemukan di cabang submission")
        if await _pending_holds(conn, [budget_id], exclude_submission_id):
            raise BudgetOnHoldError([(budget_id, locked[0].get("budgetcode"))])
        yield


def _field_errors(budget_code: str, item_group: str, item_name: str, amount: Decimal | None) -> list[str]:
    """Aturan wajib-isi + panjang kolom SAMA dengan import (parse.COLUMNS)."""
    row = PreviewRow(
        row_number=1, owner_code="-", item_group=item_group or "",
        item_name=item_name or "", budget_code=budget_code or "", amount=amount,
    )
    validate_rows([row])
    if amount is None or amount <= 0:
        row.errors.append("Nilai Anggaran harus lebih dari 0")
    return row.errors


async def _owner_is_detail(owner_id: int) -> bool:
    row = await fetch_one(
        "SELECT 1 AS ok FROM transaction.budgetowner WHERE ownerid = $1 AND is_detail = 'T'",
        owner_id,
    )
    return row is not None


async def _budget_code_taken(
    period_id: int, owner_id: int, branch_code: str, budget_code: str, exclude_id: int | None = None
) -> bool:
    sql = (
        "SELECT COUNT(*) AS c FROM transaction.budget WHERE budgettype = 'Y' AND periodid = $1 "
        "AND ownerid = $2 AND branchcode = $3 AND LOWER(budgetcode) = LOWER($4)"
    )
    params: list = [period_id, owner_id, branch_code, budget_code]
    if exclude_id is not None:
        params.append(exclude_id)
        sql += f" AND budgetid <> ${len(params)}"
    row = await fetch_one(sql, *params)
    return int((row or {}).get("c") or 0) > 0


async def _validate_new(data: BudgetNewRequest, branch_code: str) -> tuple[BudgetNewRequest, int]:
    """Normalisasi + validasi anggaran baru. Return (data ter-trim, period_value). ValueError bila tidak valid."""
    data = data.model_copy(update={
        "budget_code": data.budget_code.strip(),
        "item_group": data.item_group.strip(),
        "item_name": data.item_name.strip(),
    })
    errors = _field_errors(data.budget_code, data.item_group, data.item_name, data.amount)
    if errors:
        raise ValueError("; ".join(errors))
    if not branch_code:
        raise ValueError("Cabang wajib diisi")
    period_value, period_err = await _validate_period(data.period_id)
    if period_err:
        raise ValueError(period_err)
    if not await _owner_is_detail(data.owner_id):
        raise ValueError("Pemilik anggaran tidak ditemukan atau bukan pemilik level detail")
    if await _budget_code_taken(data.period_id, data.owner_id, branch_code, data.budget_code):
        raise ValueError(f"Kode Budget '{data.budget_code}' sudah ada di tahun anggaran ini")
    return data, int(period_value or 0)


async def _load_budget(budget_id: int, scope_branch: str | None) -> dict | None:
    sql, params = add_branch_filter(
        """
        SELECT b.budgetid, b.periodid, b.ownerid, b.branchcode, b.budgetcode, b.amount,
               bi.budgetitemdescription AS item_name, bp.budgetitemdescription AS item_group
        FROM transaction.budget b
        LEFT JOIN transaction.budgetitem bi ON bi.itemid = b.itemid
        LEFT JOIN transaction.budgetitem bp ON bp.itemid = bi.parentitemid
        WHERE b.budgetid = $1 AND b.budgettype = 'Y'
        """,
        [budget_id],
        "b.branchcode",
        scope_branch,
    )
    return await fetch_one(sql, *params)


async def submit_create(data: BudgetNewRequest, branch_code: str, user_id: str) -> dict:
    """Validasi lalu buat submission otorisasi `budget` (TRANS038). Tidak menulis anggaran."""
    data, period_value = await _validate_new(data, branch_code)
    from app.modules.finance.monitoring.authorization import service as authorization_service

    payload = {
        "owner_id": data.owner_id,
        "period_id": data.period_id,
        "period_value": period_value,
        "budget_code": data.budget_code,
        "item_group": data.item_group,
        "item_name": data.item_name,
        "amount": str(data.amount),
    }
    return await authorization_service.save_and_submit(
        entity_type=CREATE_ENTITY_TYPE,
        module="keuangan",
        payload=payload,
        user_id=user_id,
        branch_code=branch_code,
    )


async def submit_update(
    budget_id: int, data: BudgetEditRequest, user_id: str, scope_branch: str | None
) -> dict | None:
    """Validasi lalu buat submission otorisasi `budget_update` (TRANS037).

    None → budget tidak ada / di luar scope cabang (router → 404). Cabang submission =
    cabang budget (bukan input client), sehingga supervisor cabang itu yang mengotorisasi."""
    current = await _load_budget(budget_id, scope_branch)
    if not current:
        return None
    budget_code = data.budget_code.strip()
    item_group = data.item_group.strip()
    item_name = data.item_name.strip()
    errors = _field_errors(budget_code, item_group, item_name, data.amount)
    if errors:
        raise ValueError("; ".join(errors))
    branch_code = current.get("branchcode") or ""
    if await _budget_code_taken(
        int(current["periodid"]), int(current["ownerid"]), branch_code, budget_code, exclude_id=budget_id
    ):
        raise ValueError(f"Kode Budget '{budget_code}' sudah ada di tahun anggaran ini")

    from app.modules.finance.monitoring.authorization import service as authorization_service

    payload = {
        "budget_id": budget_id,
        "owner_id": int(current["ownerid"]),
        "period_id": int(current["periodid"]),
        "budget_code": budget_code,
        "item_group": item_group,
        "item_name": item_name,
        "amount": str(data.amount),
        "previous": {
            "budget_code": current.get("budgetcode"),
            "item_group": current.get("item_group"),
            "item_name": current.get("item_name"),
            "amount": str(current.get("amount")) if current.get("amount") is not None else None,
        },
    }
    return await authorization_service.save_and_submit(
        entity_type=UPDATE_ENTITY_TYPE,
        module="keuangan",
        payload=payload,
        user_id=user_id,
        branch_code=branch_code,
    )


async def create_from_payload(payload: dict, user_id: str, branch_code: str) -> int:
    """Dispatcher otorisasi `budget`: validasi ulang lalu `create_budget` (atomik).

    Idempoten: dispatch ulang setelah anggaran tercatat ditolak oleh cek duplikat kode
    budget (periode + pemilik + cabang) → tidak ada posting ganda."""
    data = BudgetNewRequest.model_validate({
        k: payload.get(k)
        for k in ("owner_id", "period_id", "budget_code", "item_group", "item_name", "amount")
    })
    data, _ = await _validate_new(data, branch_code)
    result = await create_budget(data, branch_code, user_id)
    return int(result["budget_id"])


async def update_from_payload(payload: dict, user_id: str, branch_code: str) -> int:
    """Dispatcher otorisasi `budget_update`: budget WAJIB milik cabang submission.

    Idempoten: menulis nilai yang sama berulang kali menghasilkan state yang sama."""
    raw_id = payload.get("budget_id")
    if raw_id is None:
        raise ValueError("Payload edit anggaran tanpa budget_id")
    budget_id = int(raw_id)
    if not branch_code:
        raise ValueError("Submission edit anggaran tanpa cabang")
    data = BudgetEditRequest.model_validate({
        k: payload.get(k) for k in ("budget_code", "item_group", "item_name", "amount")
    })
    budget_code = data.budget_code.strip()
    item_group = data.item_group.strip()
    item_name = data.item_name.strip()
    errors = _field_errors(budget_code, item_group, item_name, data.amount)
    if errors:
        raise ValueError("; ".join(errors))
    await edit_budget(
        budget_id, budget_code, item_group, item_name, data.amount, user_id, branch_code=branch_code,
    )
    return budget_id


async def submit_delete(budget_id: int, user_id: str, scope_branch: str | None) -> dict | None:
    """Ajukan hapus anggaran → submission otorisasi `budget_delete` (PENDING).

    None → budget tidak ada / di luar scope cabang (router → 404). Cabang submission =
    cabang budget. Budget yang sudah punya realisasi ditolak sejak pengajuan (dispatcher
    memvalidasi ulang)."""
    current = await _load_budget(budget_id, scope_branch)
    if not current:
        return None
    realization = await fetch_one(
        "SELECT realization FROM transaction.budget WHERE budgetid = $1", budget_id
    )
    if await _has_realization(budget_id, (realization or {}).get("realization")):
        raise ValueError(_HAS_REALIZATION_MSG)

    from app.modules.finance.monitoring.authorization import service as authorization_service

    payload = {
        "budget_id": budget_id,
        "owner_id": int(current["ownerid"]),
        "period_id": int(current["periodid"]),
        "budget_code": current.get("budgetcode"),
        "item_group": current.get("item_group"),
        "item_name": current.get("item_name"),
        "amount": str(current.get("amount")) if current.get("amount") is not None else None,
    }
    return await authorization_service.save_and_submit(
        entity_type=DELETE_ENTITY_TYPE,
        module="keuangan",
        payload=payload,
        user_id=user_id,
        branch_code=current.get("branchcode") or "",
    )


async def delete_from_payload(payload: dict, user_id: str, branch_code: str) -> int:
    """Dispatcher otorisasi `budget_delete`: hapus atomik, budget WAJIB milik cabang submission.

    Idempoten: dispatch ulang setelah terhapus → budget tidak ditemukan → gagal, tanpa tulis."""
    budget_id = payload_budget_id(payload)
    await delete_budget(budget_id, branch_code=branch_code)
    return budget_id


# ── Transactions (Realisasi) ───────────────────────────────────────────────────

async def get_budget_transactions(
    budget_id: int,
    page: int = 1,
    limit: int = 25,
    begin_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> BudgetTransactionListResponse:
    """Get budget transactions (realisasi) for a budget."""
    page = max(1, page)
    limit = max(1, min(100, limit))

    conds = ["bt.budgetid = $1"]
    params: list = [budget_id]

    if begin_date:
        params.append(begin_date)
        conds.append(f"t.actualdate >= TO_DATE(${len(params)}, 'YYYY-MM-DD')")

    if end_date:
        params.append(end_date)
        conds.append(f"t.actualdate < TO_DATE(${len(params)}, 'YYYY-MM-DD') + INTERVAL '1 day'")

    where_clause = "WHERE " + " AND ".join(conds)

    total_row = await fetch_one(
        f"SELECT CAST(COUNT(*) AS INTEGER) AS c FROM transaction.budgettransaction bt "
        f"JOIN transaction.transactionitem ti ON ti.transactionitemid = bt.transactionitemid "
        f"JOIN transaction.transaction t ON t.transactionid = ti.transactionid "
        f"{where_clause}",
        *params,
    )
    total = int((total_row or {}).get("c", 0))

    p_limit = len(params) + 1
    p_offset = len(params) + 2

    rows = await fetch_all(
        f"""
        SELECT
            bt.transactionitemid,
            t.actualdate,
            t.transactioncode,
            tt.description      AS transaction_type_name,
            t.transactionno     AS no_transaksi,
            CASE WHEN bt.budgettranstype = 'A' THEN ti.amount ELSE 0 END AS realization_amount,
            CASE WHEN bt.budgettranstype != 'A' THEN ti.amount ELSE 0 END AS return_amount,
            bt.budgettranstype,
            t.referenceno       AS reference_no,
            t.description       AS description,
            t.inputer
        FROM transaction.budgettransaction bt
        JOIN transaction.transactionitem ti ON ti.transactionitemid = bt.transactionitemid
        JOIN transaction.transaction t ON t.transactionid = ti.transactionid
        LEFT JOIN transaction.transactiontype tt ON tt.transactioncode = t.transactioncode
        {where_clause}
        ORDER BY t.actualdate ASC, bt.transactionitemid ASC
        LIMIT ${p_limit} OFFSET ${p_offset}
        """,
        *(params + [limit, (page - 1) * limit]),
    )

    total_pages = (total + limit - 1) // limit if total else 0

    trans_rows = [
        BudgetTransactionRow(
            transaction_item_id=r["transactionitemid"],
            actual_date=str(r["actualdate"])[:10] if r["actualdate"] else "",
            transaction_code=r["transactioncode"],
            transaction_type_name=r["transaction_type_name"],
            transaction_no=r["no_transaksi"],
            realization_amount=Decimal(str(r["realization_amount"])) if r["realization_amount"] else Decimal(0),
            return_amount=Decimal(str(r["return_amount"])) if r["return_amount"] else Decimal(0),
            budget_trans_type=r["budgettranstype"],
            reference_no=r["reference_no"],
            description=r["description"],
            inputer=r["inputer"],
        )
        for r in rows
    ]

    return BudgetTransactionListResponse(
        budget_id=budget_id,
        rows=trans_rows,
        pagination=Pagination(
            page=page,
            limit=limit,
            total=total,
            total_pages=total_pages,
        ),
    )


# ── Search ────────────────────────────────────────────────────────────────────

async def search_budget_codes(
    actual_date: str,
    branch_code: str,
    filter_category: Optional[str] = None,
    filter_text: Optional[str] = None,
) -> list[BudgetCodeSearchRow]:
    """Search budget codes based on transaction date and filters."""
    # Extract year from actual_date
    year = int(actual_date[:4]) if actual_date else 2026

    conds = [
        "b.budgettype = 'Y'",
        "b.isdetail = 'F'",
        "b.branchcode = $1",
        "bp.periodvalue = $2",
    ]
    params: list = [branch_code, year]

    # Add filter based on category
    if filter_text:
        filter_text_lower = f"%{filter_text.strip().lower()}%"

        if filter_category == "1":  # Code search
            params.append(filter_text_lower)
            conds.append(f"LOWER(b.budgetcode) LIKE ${len(params)}")
        elif filter_category == "2":  # Item group search
            params.append(filter_text_lower)
            conds.append(f"LOWER(bi_parent.budgetitemdescription) LIKE ${len(params)}")
        elif filter_category == "3":  # Item detail search
            params.append(filter_text_lower)
            conds.append(f"LOWER(bi.budgetitemdescription) LIKE ${len(params)}")
        else:  # All (default)
            params.append(filter_text_lower)
            params.append(filter_text_lower)
            params.append(filter_text_lower)
            conds.append(
                f"(LOWER(b.budgetcode) LIKE ${len(params) - 2} "
                f"OR LOWER(bi_parent.budgetitemdescription) LIKE ${len(params) - 1} "
                f"OR LOWER(bi.budgetitemdescription) LIKE ${len(params)})"
            )

    where_clause = "WHERE " + " AND ".join(conds)

    rows = await fetch_all(
        f"""
        SELECT
            b.budgetid,
            b.budgetcode,
            bo.ownername,
            bi_parent.budgetitemdescription AS item_group,
            bi.budgetitemdescription AS item_name
        FROM transaction.budget b
        JOIN transaction.budgetowner bo ON bo.ownerid = b.ownerid
        JOIN transaction.budgetitem bi ON bi.itemid = b.itemid AND bi.is_detail = 'T'
        LEFT JOIN transaction.budgetitem bi_parent ON bi_parent.itemid = bi.parentitemid
        JOIN transaction.budgetperiod bp ON bp.periodid = b.periodid AND bp.parentperiodid IS NULL
        {where_clause}
        LIMIT 50
        """,
        *params,
    )

    return [
        BudgetCodeSearchRow(
            budget_id=r["budgetid"],
            budget_code=r["budgetcode"],
            budget_owner=r["ownername"],
            item_group=r["item_group"],
            item_name=r["item_name"],
        )
        for r in rows
    ]


# ── Parameter Master: BudgetItem ──────────────────────────────────────────────

async def list_master_items(owner_id: Optional[int] = None, branch_code: Optional[str] = None) -> list[BudgetMasterItemRow]:
    """List all budget items (master data) with optional owner filter."""
    conds = []
    params: list = []
    if owner_id is not None:
        params.append(owner_id)
        conds.append(f"bi.ownerid = ${len(params)}")
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    rows = await fetch_all(
        f"""
        SELECT
            bi.itemid, bi.budgetitemcode, bi.budgetitemdescription,
            bi.level, bi.is_detail, bi.parentitemid, bi.ownerid, bi.branchcode,
            p.budgetitemdescription AS parent_description,
            bo.ownername
        FROM transaction.budgetitem bi
        LEFT JOIN transaction.budgetitem p ON p.itemid = bi.parentitemid
        LEFT JOIN transaction.budgetowner bo ON bo.ownerid = bi.ownerid
        {where}
        ORDER BY bi.level, bi.budgetitemcode
        """,
        *params,
    )
    return [
        BudgetMasterItemRow(
            item_id=r["itemid"],
            item_code=r["budgetitemcode"] or "",
            item_description=r["budgetitemdescription"] or "",
            level=r["level"],
            is_detail=r["is_detail"],
            parent_item_id=r["parentitemid"],
            parent_description=r["parent_description"],
            owner_id=r["ownerid"],
            owner_name=r["ownername"],
            branch_code=r["branchcode"],
        )
        for r in rows
    ]


async def create_master_item(data: BudgetMasterItemRequest) -> dict:
    """Create a new budget item (master data)."""
    row = await fetch_one(
        """
        INSERT INTO transaction.budgetitem
            (budgetitemcode, budgetitemdescription, level, is_detail, parentitemid, ownerid, branchcode)
        VALUES ($1, $2, $3, $4, $5, $6, $7)
        RETURNING itemid
        """,
        data.item_code,
        data.item_description,
        data.level,
        data.is_detail,
        data.parent_item_id,
        data.owner_id,
        data.branch_code,
    )
    return {"item_id": row["itemid"]}


async def update_master_item(item_id: int, data: BudgetMasterItemRequest) -> dict:
    """Update a budget item (master data)."""
    row = await fetch_one(
        """
        UPDATE transaction.budgetitem
        SET budgetitemcode=$1, budgetitemdescription=$2, level=$3, is_detail=$4,
            parentitemid=$5, ownerid=$6, branchcode=$7
        WHERE itemid=$8
        RETURNING itemid
        """,
        data.item_code,
        data.item_description,
        data.level,
        data.is_detail,
        data.parent_item_id,
        data.owner_id,
        data.branch_code,
        item_id,
    )
    if not row:
        raise ValueError(f"Budget item {item_id} not found")
    return {"item_id": item_id}


async def delete_master_item(item_id: int) -> None:
    """Delete a budget item (master data). Raises if item has children or is used in budgets."""
    async with transaction() as conn:
        child_count = await fetch_one(
            "SELECT CAST(COUNT(*) AS INTEGER) AS c FROM transaction.budgetitem WHERE parentitemid=$1",
            item_id,
            conn=conn,
        )
        if int((child_count or {}).get("c", 0)) > 0:
            raise ValueError("Item memiliki sub-item. Hapus sub-item terlebih dahulu.")
        used_count = await fetch_one(
            "SELECT CAST(COUNT(*) AS INTEGER) AS c FROM transaction.budget WHERE itemid=$1",
            item_id,
            conn=conn,
        )
        if int((used_count or {}).get("c", 0)) > 0:
            raise ValueError("Item sudah digunakan di anggaran. Tidak bisa dihapus.")
        await execute("DELETE FROM transaction.budgetitem WHERE itemid=$1", item_id, conn=conn)


# ── Parameter Master: BudgetPeriod ────────────────────────────────────────────

async def list_master_periods() -> list[BudgetMasterPeriodRow]:
    """List all budget periods (year roots) with child count."""
    rows = await fetch_all(
        """
        SELECT
            bp.periodid, bp.periodvalue, bp.isopen,
            CAST(COUNT(c.periodid) AS INTEGER) AS child_count
        FROM transaction.budgetperiod bp
        LEFT JOIN transaction.budgetperiod c ON c.parentperiodid = bp.periodid
        WHERE bp.parentperiodid IS NULL
        GROUP BY bp.periodid, bp.periodvalue, bp.isopen
        ORDER BY bp.periodvalue DESC
        """
    )
    return [
        BudgetMasterPeriodRow(
            period_id=r["periodid"],
            period_value=r["periodvalue"],
            is_open=r["isopen"],
            child_count=r["child_count"],
        )
        for r in rows
    ]


async def create_master_period(year: int) -> dict:
    """Create a new budget period year + 12 months automatically.

    `periodid` NOT NULL tanpa default di DB → wajib nextval(seq_budgetperiod) (dulu INSERT gagal).
    """
    async with transaction() as conn:
        existing = await fetch_one(
            "SELECT periodid FROM transaction.budgetperiod WHERE periodvalue=$1 AND parentperiodid IS NULL",
            year,
            conn=conn,
        )
        if existing:
            raise ValueError(f"Periode tahun {year} sudah ada.")
        root = await fetch_one(
            """
            INSERT INTO transaction.budgetperiod (periodid, periodvalue, isopen, parentperiodid)
            VALUES (nextval('transaction.seq_budgetperiod'), $1, 'T', NULL)
            RETURNING periodid
            """,
            year,
            conn=conn,
        )
        root_id = root["periodid"]
        for month in range(1, 13):
            await execute(
                """
                INSERT INTO transaction.budgetperiod (periodid, periodvalue, isopen, parentperiodid)
                VALUES (nextval('transaction.seq_budgetperiod'), $1, 'T', $2)
                """,
                month,
                root_id,
                conn=conn,
            )
        return {"period_id": root_id, "year": year, "months_created": 12}
