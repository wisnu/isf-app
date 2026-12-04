from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from fastapi import HTTPException

from app.shared import db as _db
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




# ── Otorisasi: validator, hold guard, dispatcher ──────────────────────────────
# Satu-satunya jalur tulis transaction.budgetowner / budgetownerhierarchy untuk wakaf
# adalah dispatcher `create_from_payload` (dipanggil otorisasi setelah checker approve).

_ACTIONS = ("create", "edit", "delete")
_CODE_MAX = 10
_NAME_MAX = 100
_ENTITY = "budget_owner"

# Allowlist key dari client per action; key lain dibuang.
_ALLOWED_KEYS = {
    "create": ("owner_code", "owner_name", "is_detail", "parent_owner_id", "status"),
    "edit": ("owner_id", "owner_name", "status"),
    "delete": ("owner_id",),
}


def _text(payload: dict, key: str, max_len: int) -> str:
    v = payload.get(key)
    if not isinstance(v, str) or not v.strip():
        raise HTTPException(422, f"{key} wajib diisi")
    v = v.strip()
    if len(v) > max_len:
        raise HTTPException(422, f"{key} maksimal {max_len} karakter")
    return v


def _choice(payload: dict, key: str, allowed: tuple[str, ...], default: str) -> str:
    v = payload.get(key, default)
    if v is None:
        v = default
    if not isinstance(v, str) or v.strip().upper() not in allowed:
        raise HTTPException(422, f"{key} harus salah satu dari {'/'.join(allowed)}")
    return v.strip().upper()


def _int_id(payload: dict, key: str, required: bool = True) -> int | None:
    v = payload.get(key)
    if v is None or v == "":
        if required:
            raise HTTPException(422, f"{key} wajib diisi")
        return None
    if isinstance(v, bool):
        raise HTTPException(422, f"{key} tidak valid")
    if isinstance(v, str) and v.strip().isdigit():
        v = int(v.strip())
    if not isinstance(v, int) or v <= 0:
        raise HTTPException(422, f"{key} tidak valid")
    return v


async def _lock_owner(conn: Any, owner_id: int, lock: bool) -> dict | None:
    return await fetch_one(
        "SELECT ownerid, ownercode, ownername, level, is_detail, status "
        "FROM transaction.budgetowner WHERE ownerid = $1" + (" FOR UPDATE" if lock else ""),
        owner_id, conn=conn,
    )


async def _validate(payload: dict, conn: Any = None, lock: bool = False) -> dict:
    """Validasi + normalisasi payload; kembalikan payload baru (selalu berisi `action`).

    `lock=True` (dispatcher, di dalam transaksi): baris owner target / parent dikunci
    `FOR UPDATE` agar kondisi tidak berubah antara cek dan tulis (B15)."""
    if not isinstance(payload, dict):
        raise HTTPException(422, "payload tidak valid")
    action = payload.get("action")
    if action not in _ACTIONS:
        raise HTTPException(422, "action harus create, edit, atau delete")
    src = {k: payload[k] for k in _ALLOWED_KEYS[action] if k in payload}
    out: dict = {"action": action}

    if action == "create":
        code = _text(src, "owner_code", _CODE_MAX)
        name = _text(src, "owner_name", _NAME_MAX)
        is_detail = _choice(src, "is_detail", ("T", "F"), "T")
        status = _choice(src, "status", ("A", "N"), "A")
        parent_id = _int_id(src, "parent_owner_id", required=(is_detail == "T"))
        dup = await fetch_one(
            "SELECT ownerid FROM transaction.budgetowner WHERE UPPER(ownercode) = UPPER($1)",
            code, conn=conn,
        )
        if dup:
            raise HTTPException(409, f"Kode pemilik '{code}' sudah digunakan")
        level, parent_code, parent_name = 1, None, None
        if parent_id:
            parent = await _lock_owner(conn, parent_id, lock)
            if not parent:
                raise HTTPException(422, "Parent tidak ditemukan")
            if parent["is_detail"] != "F":
                raise HTTPException(422, "Parent harus bertipe Induk (is_detail='F')")
            level = int(parent["level"]) + 1
            parent_code, parent_name = parent["ownercode"], parent["ownername"]
        out.update(
            owner_code=code, owner_name=name, is_detail=is_detail, status=status,
            parent_owner_id=parent_id, level=level,
            parent_owner_code=parent_code, parent_owner_name=parent_name,
        )
        return out

    owner_id = _int_id(src, "owner_id")
    row = await _lock_owner(conn, owner_id, lock)
    if not row:
        raise HTTPException(404, "Pemilik anggaran tidak ditemukan")
    out["owner_id"] = owner_id

    if action == "edit":
        out["owner_name"] = _text(src, "owner_name", _NAME_MAX)
        out["status"] = _choice(src, "status", ("A", "N"), "A")
        out["before"] = {
            "owner_code": row["ownercode"], "owner_name": row["ownername"], "status": row["status"],
        }
        return out

    # delete
    child = await fetch_one(
        "SELECT EXISTS(SELECT 1 FROM transaction.budgetowner WHERE parentownerid = $1) AS x",
        owner_id, conn=conn,
    )
    if child and child["x"]:
        raise HTTPException(409, "Tidak bisa dihapus — ada pemilik anggaran child")
    # Kolom nyata: transaction.budget.ownerid (bug lama T2: kolom salah + exception ditelan).
    used = await fetch_one(
        "SELECT EXISTS(SELECT 1 FROM transaction.budget WHERE ownerid = $1) AS x",
        owner_id, conn=conn,
    )
    if used and used["x"]:
        raise HTTPException(409, "Tidak bisa dihapus — ada data anggaran yang merujuk record ini")
    out["before"] = {
        "owner_code": row["ownercode"], "owner_name": row["ownername"],
        "is_detail": row["is_detail"], "level": row["level"], "status": row["status"],
    }
    return out


async def validate_payload(payload: dict, branch_code: str) -> dict:
    """Validator otorisasi (saat submit): checker tidak menerima submission yang pasti gagal."""
    return await _validate(payload)


def _hold_key(payload: dict) -> tuple[str, str]:
    """(jenis, kunci) objek: create → kode (upper); edit/delete → owner_id."""
    if not isinstance(payload, dict):
        raise HTTPException(422, "payload tidak valid")
    if payload.get("action") == "create":
        code = payload.get("owner_code")
        if not isinstance(code, str) or not code.strip():
            raise HTTPException(422, "owner_code wajib diisi")
        return "code", code.strip().upper()
    owner_id = _int_id(payload, "owner_id")
    return "id", str(owner_id)


_HOLD_BY_ID = """
    SELECT EXISTS(
        SELECT 1 FROM otorisasi.submission
        WHERE entity_type = 'budget_owner' AND status IN ('PENDING', 'PROCESSING')
          AND payload->>'owner_id' = $1 AND id <> $2
    ) AS x
"""
_HOLD_BY_CODE = """
    SELECT EXISTS(
        SELECT 1 FROM otorisasi.submission
        WHERE entity_type = 'budget_owner' AND status IN ('PENDING', 'PROCESSING')
          AND upper(payload->>'owner_code') = $1 AND id <> $2
    ) AS x
"""


@asynccontextmanager
async def hold_guard(
    payload: dict, branch_code: str, exclude_submission_id: int | None = None,
) -> AsyncIterator[None]:
    """Satu perubahan tertunda per objek pemilik anggaran (dipasang otorisasi di semua
    jalur submit). Advisory lock ditahan sampai blok submit selesai, jadi pengajuan
    kedua yang bersamaan menunggu lalu melihat submission pertama → 409."""
    kind, key = _hold_key(payload)
    async with _db.get_pool().acquire() as conn:
        async with conn.transaction():
            await conn.fetchval(
                "SELECT pg_advisory_xact_lock(hashtext($1))", f"otorisasi:{_ENTITY}:{key}",
            )
            row = await conn.fetchrow(
                _HOLD_BY_ID if kind == "id" else _HOLD_BY_CODE,
                key, exclude_submission_id if exclude_submission_id is not None else -1,
            )
            if row and row["x"]:
                raise HTTPException(
                    409, "Masih ada perubahan pemilik anggaran ini yang menunggu otorisasi",
                )
            yield


async def create_from_payload(payload: dict, user_id: str, branch_code: str) -> int | None:
    """Dispatcher otorisasi. Satu transaksi: budgetowner + budgetownerhierarchy atomik;
    validasi ulang di dalam transaksi dengan FOR UPDATE. `user_id` = maker (inputer asli)."""
    async with transaction() as conn:
        data = await _validate(payload, conn=conn, lock=True)
        action = data["action"]
        if action == "create":
            return await _create(data, user_id, branch_code, conn)
        if action == "edit":
            await _update(data, user_id, branch_code, conn)
            return None
        await _delete(data, conn)
        return None


async def _create(data: dict, user_id: str, branch_code: str, conn: Any) -> int:
    # PK tanpa default/identity di DB legacy → pakai sequence legacy secara eksplisit
    # (transaction.seq_budgetowner / seq_budgetownerhierarchy).
    row = await fetch_one(
        """
        INSERT INTO transaction.budgetowner
            (ownerid, ownercode, ownername, level, is_detail, parentownerid, status, userpengubah, terminalubah)
        VALUES (nextval('transaction.seq_budgetowner'), $1, $2, $3, $4, $5, $6, $7, $8)
        RETURNING ownerid
        """,
        data["owner_code"], data["owner_name"], data["level"], data["is_detail"],
        data["parent_owner_id"], data["status"], user_id, branch_code,
        conn=conn,
    )
    owner_id = int(row["ownerid"])
    await _insert_hierarchy(owner_id, data["parent_owner_id"], conn=conn)
    return owner_id


async def _insert_hierarchy(owner_id: int, parent_owner_id: int | None, conn: Any = None) -> None:
    await execute(
        "INSERT INTO transaction.budgetownerhierarchy (hierarchyid, childownerid, parentownerid, level) "
        "VALUES (nextval('transaction.seq_budgetownerhierarchy'), $1, $1, 0)",
        owner_id, conn=conn,
    )
    if not parent_owner_id:
        return
    ancestors = await fetch_all(
        """
        SELECT parentownerid, level
        FROM transaction.budgetownerhierarchy
        WHERE childownerid = $1
        ORDER BY level
        """,
        parent_owner_id, conn=conn,
    )
    for anc in ancestors:
        await execute(
            "INSERT INTO transaction.budgetownerhierarchy (hierarchyid, childownerid, parentownerid, level) "
            "VALUES (nextval('transaction.seq_budgetownerhierarchy'), $1, $2, $3)",
            owner_id, anc["parentownerid"], int(anc["level"]) + 1,
            conn=conn,
        )


async def _update(data: dict, user_id: str, branch_code: str, conn: Any) -> None:
    await execute(
        """
        UPDATE transaction.budgetowner
        SET ownername = $1, status = $2, userpengubah = $3, terminalubah = $4,
            tglubah = CURRENT_TIMESTAMP
        WHERE ownerid = $5
        """,
        data["owner_name"], data["status"], user_id, branch_code, data["owner_id"],
        conn=conn,
    )


async def _delete(data: dict, conn: Any) -> None:
    owner_id = data["owner_id"]
    await execute(
        "DELETE FROM transaction.budgetownerhierarchy WHERE childownerid = $1", owner_id, conn=conn
    )
    await execute("DELETE FROM transaction.budgetowner WHERE ownerid = $1", owner_id, conn=conn)
