from __future__ import annotations

from contextlib import nullcontext

from fastapi import HTTPException

from app.shared.db import execute, fetch_all, fetch_one, transaction


# ── List ──────────────────────────────────────────────────────────────────────

async def list_budget_owners(page: int = 1, limit: int = 25, q: str | None = None) -> dict:
    page  = max(1, page)
    limit = max(1, min(100, limit))

    where  = ""
    params: list = []
    if q and q.strip():
        params.append(f"%{q.strip().lower()}%")
        where = "WHERE LOWER(ownercode) LIKE $1 OR LOWER(ownername) LIKE $1"

    total_row = await fetch_one(
        f"SELECT CAST(COUNT(*) AS INTEGER) AS c FROM transaction.budgetowner {where}",
        *params,
    )
    total = int((total_row or {}).get("c", 0))

    p_limit  = len(params) + 1
    p_offset = len(params) + 2
    rows = await fetch_all(
        f"""
        SELECT ownerid AS owner_id, ownercode AS owner_code, ownername AS owner_name,
               level, is_detail, parentownerid AS parent_owner_id, status
        FROM transaction.budgetowner
        {where}
        ORDER BY ownercode
        LIMIT ${p_limit} OFFSET ${p_offset}
        """,
        *(params + [limit, (page - 1) * limit]),
    )

    total_pages = (total + limit - 1) // limit if total else 0
    return {
        "rows": [dict(r) for r in rows],
        "pagination": {"page": page, "limit": limit, "total": total, "total_pages": total_pages},
    }


# ── Detail ────────────────────────────────────────────────────────────────────

async def get_budget_owner(owner_id: int) -> dict:
    row = await fetch_one(
        """
        SELECT ownerid AS owner_id, ownercode AS owner_code, ownername AS owner_name,
               level, is_detail, parentownerid AS parent_owner_id, status,
               CAST(tglubah AS TEXT) AS updated_date, userpengubah AS updated_by,
               terminalubah AS updated_terminal
        FROM transaction.budgetowner
        WHERE ownerid = $1
        """,
        owner_id,
    )
    if not row:
        raise HTTPException(404, "Pemilik anggaran tidak ditemukan")
    return dict(row)


# ── Lookup ────────────────────────────────────────────────────────────────────

async def lookup_groups(q: str | None = None) -> list[dict]:
    if q and q.strip():
        p = f"%{q.strip().lower()}%"
        rows = await fetch_all(
            """
            SELECT ownerid AS owner_id, ownercode AS owner_code, ownername AS owner_name, is_detail
            FROM transaction.budgetowner
            WHERE is_detail = 'F' AND status = 'A'
              AND (LOWER(ownercode) LIKE $1 OR LOWER(ownername) LIKE $1)
            ORDER BY ownername
            LIMIT 50
            """,
            p,
        )
    else:
        rows = await fetch_all(
            """
            SELECT ownerid AS owner_id, ownercode AS owner_code, ownername AS owner_name, is_detail
            FROM transaction.budgetowner
            WHERE is_detail = 'F' AND status = 'A'
            ORDER BY ownername
            LIMIT 100
            """,
        )
    return [dict(r) for r in rows]


def _savepoint(conn):
    """Nested transaction (SAVEPOINT) bila ada `conn`; tanpa conn → no-op."""
    return conn.transaction() if conn is not None else nullcontext()


# ── Otorisasi dispatcher ──────────────────────────────────────────────────────

async def create_from_payload(payload: dict, user_id: str, branch_code: str) -> int | None:
    # Satu transaksi: budgetowner + budgetownerhierarchy atomik (dispatcher gagal → rollback penuh).
    async with transaction() as conn:
        action = payload.get("action", "create")
        if action == "create":
            return await _create(payload, user_id, branch_code, conn=conn)
        elif action == "edit":
            await _update(payload, user_id, branch_code, conn=conn)
            return None
        elif action == "delete":
            await _delete(payload, conn=conn)
            return None
        raise ValueError(f"Unknown action: {action}")


async def _create(payload: dict, user_id: str, branch_code: str, conn=None) -> int:
    ownercode     = (payload.get("owner_code") or "").strip()
    ownername     = (payload.get("owner_name") or "").strip()
    is_detail     = payload.get("is_detail", "T")
    parentownerid = payload.get("parent_owner_id") or None
    status        = payload.get("status", "A")

    if not ownercode:
        raise HTTPException(422, "owner_code wajib diisi")
    if not ownername:
        raise HTTPException(422, "owner_name wajib diisi")
    if is_detail == "T" and not parentownerid:
        raise HTTPException(422, "parent_owner_id wajib diisi untuk node detail")

    existing = await fetch_one(
        "SELECT ownerid FROM transaction.budgetowner WHERE ownercode = $1", ownercode, conn=conn
    )
    if existing:
        raise HTTPException(409, f"Kode pemilik '{ownercode}' sudah digunakan")

    level = 1
    if parentownerid:
        parent = await fetch_one(
            "SELECT level, is_detail FROM transaction.budgetowner WHERE ownerid = $1",
            parentownerid,
            conn=conn,
        )
        if not parent:
            raise HTTPException(422, "Parent tidak ditemukan")
        if parent["is_detail"] == "T":
            raise HTTPException(422, "Parent harus bertipe Induk (is_detail='F')")
        level = int(parent["level"]) + 1

    # PK legacy tanpa default/identity → id dari sequence (sama dengan wakaf):
    # transaction.seq_budgetowner / seq_budgetownerhierarchy. Jangan MAX+1 (race).
    row = await fetch_one(
        """
        INSERT INTO transaction.budgetowner
            (ownerid, ownercode, ownername, level, is_detail, parentownerid, status,
             userpengubah, terminalubah)
        VALUES (nextval('transaction.seq_budgetowner'), $1, $2, $3, $4, $5, $6, $7, $8)
        RETURNING ownerid
        """,
        ownercode, ownername, level, is_detail, parentownerid, status, user_id, branch_code,
        conn=conn,
    )
    ownerid = int(row["ownerid"])
    await _insert_hierarchy(ownerid, parentownerid, conn=conn)
    return ownerid


async def _insert_hierarchy(ownerid: int, parentownerid: int | None, conn=None) -> None:
    await execute(
        "INSERT INTO transaction.budgetownerhierarchy (hierarchyid, childownerid, parentownerid, level) "
        "VALUES (nextval('transaction.seq_budgetownerhierarchy'), $1, $1, 0)",
        ownerid,
        conn=conn,
    )
    if not parentownerid:
        return
    ancestors = await fetch_all(
        """
        SELECT parentownerid, level
        FROM transaction.budgetownerhierarchy
        WHERE childownerid = $1
        ORDER BY level
        """,
        parentownerid,
        conn=conn,
    )
    for anc in ancestors:
        await execute(
            "INSERT INTO transaction.budgetownerhierarchy (hierarchyid, childownerid, parentownerid, level) "
            "VALUES (nextval('transaction.seq_budgetownerhierarchy'), $1, $2, $3)",
            ownerid, anc["parentownerid"], int(anc["level"]) + 1,
            conn=conn,
        )


async def _update(payload: dict, user_id: str, branch_code: str, conn=None) -> None:
    ownerid   = payload.get("owner_id")
    ownername = (payload.get("owner_name") or "").strip()
    status    = payload.get("status", "A")

    if not ownerid:
        raise HTTPException(422, "owner_id wajib diisi")
    if not ownername:
        raise HTTPException(422, "owner_name wajib diisi")

    existing = await fetch_one(
        "SELECT ownerid FROM transaction.budgetowner WHERE ownerid = $1", ownerid, conn=conn
    )
    if not existing:
        raise HTTPException(404, "Pemilik anggaran tidak ditemukan")

    await execute(
        """
        UPDATE transaction.budgetowner
        SET ownername = $1, status = $2, userpengubah = $3, terminalubah = $4,
            tglubah = CURRENT_TIMESTAMP
        WHERE ownerid = $5
        """,
        ownername, status, user_id, branch_code, ownerid,
        conn=conn,
    )


async def _delete(payload: dict, conn=None) -> None:
    ownerid = payload.get("owner_id")
    if not ownerid:
        raise HTTPException(422, "owner_id wajib diisi")

    has_children = await fetch_one(
        "SELECT EXISTS(SELECT 1 FROM transaction.budgetowner WHERE parentownerid = $1) AS x",
        ownerid,
        conn=conn,
    )
    if has_children and has_children["x"]:
        raise HTTPException(409, "Tidak bisa dihapus — ada pemilik anggaran child")

    # Keputusan 2026-12-04: cek ini dulu memakai kolom `budgetownerid` yang tidak ada
    # (error diabaikan → cek tidak pernah jalan). Kolom nyata: transaction.budget.ownerid.
    has_budget = await fetch_one(
        "SELECT EXISTS(SELECT 1 FROM transaction.budget WHERE ownerid = $1) AS x",
        ownerid,
        conn=conn,
    )
    if has_budget and has_budget["x"]:
        raise HTTPException(409, "Tidak bisa dihapus — ada data anggaran yang merujuk record ini")

    await execute(
        "DELETE FROM transaction.budgetownerhierarchy WHERE childownerid = $1", ownerid, conn=conn
    )
    await execute(
        "DELETE FROM transaction.budgetowner WHERE ownerid = $1", ownerid, conn=conn
    )
