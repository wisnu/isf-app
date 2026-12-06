"""Business logic Inventaris ATK (generalaffair/stationery) — portal ZAKAT.

Tabel (schema `personalia`): inventoryunit, inventory (invtype='N'), inventorystock,
transaction (transactiontype='I'), transactionitem (transactionitemtype='I'),
inventorytransaction (invtranstype R|T|U|D|S), inventorytransactionitem.

Prinsip:
- Direct write teraudit (inputuser/edituser/tanggal) — tanpa otorisasi, tanpa posting GL.
- Mutasi stok atomik: satu `conn.transaction()`; baris `inventorystock` dikunci
  `FOR UPDATE` terurut `invid ASC` (cegah deadlock); stok tidak boleh negatif.
- Edit (PUT) hanya untuk R/T/U/D dan hanya bila tanggal transaksi (lama & baru) > tanggal
  Stock Opname terakhir cabang; Stock Opname immutable.
- `transactionno` auto dari `personalia.custom_idgen` (idname='TRANSACTION',
  idcode '{YYYY}{M}.{Branch}', nomor '{idcode}.{0000001}').
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import asyncpg

from app.shared import db as _db
from app.shared.actor import require_actor
from app.shared.scope import add_branch_filter

from .schema import ItemBody, TxBody, UnitBody

LOCK_INVENTORYUNIT = 90140601
LOCK_INVENTORY = 90140602
LOCK_INVENTORYSTOCK = 90140603
LOCK_TRANSACTION = 90140604
LOCK_TRANSACTIONITEM = 90140605

MAX_PAGE_SIZE = 200


# ── Error ────────────────────────────────────────────────────────────────────


class StationeryError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _not_found(message: str) -> StationeryError:
    return StationeryError(404, "NOT_FOUND", message)


def _conflict(message: str, code: str = "CONFLICT") -> StationeryError:
    return StationeryError(409, code, message)


def _invalid(message: str, code: str = "VALIDATION_ERROR") -> StationeryError:
    return StationeryError(422, code, message)


# ── Tipe transaksi ───────────────────────────────────────────────────────────


@dataclass(frozen=True)
class TxKind:
    path: str
    trans_type: str  # inventorytransaction.invtranstype
    direction: str  # 'in' | 'out' | 'set'
    item_type: str  # inventorytransactionitem.invtransitemtype
    in_sub: str | None  # invintransitemtype
    out_sub: str | None  # invouttransitemtype
    label: str


TX_KINDS: dict[str, TxKind] = {
    "receipts": TxKind("receipts", "R", "in", "I", "R", None, "Penerimaan"),
    "returns": TxKind("returns", "T", "out", "O", None, "R", "Retur"),
    "usages": TxKind("usages", "U", "out", "O", None, "U", "Pemakaian"),
    "disposals": TxKind("disposals", "D", "out", "O", None, "D", "Hilang/Rusak"),
    "stock-opnames": TxKind("stock-opnames", "S", "set", "S", None, None, "Stock Opname"),
}


def get_kind(tx_type: str) -> TxKind:
    kind = TX_KINDS.get(tx_type)
    if kind is None:
        raise _not_found("Jenis transaksi tidak dikenal")
    return kind


# ── Helper umum ──────────────────────────────────────────────────────────────


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _total_pages(total: int, page_size: int) -> int:
    return (total + page_size - 1) // page_size if total else 0


def _paged(rows: list[dict], total: int, page: int, page_size: int) -> dict:
    return {
        "rows": rows,
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": _total_pages(total, page_size),
        },
    }


def _clamp(page: int, page_size: int) -> tuple[int, int]:
    return max(1, int(page)), max(1, min(int(page_size), MAX_PAGE_SIZE))


def _dec(value: Any) -> Decimal:
    if value is None:
        return Decimal("0")
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _num(value: Any) -> float:
    return float(_dec(value))


def _norm_branch(value: str | None) -> str | None:
    v = (value or "").strip().upper()
    return v or None


def _need_branch(value: str | None) -> str:
    b = _norm_branch(value)
    if not b:
        raise _invalid("Cabang wajib diisi")
    return b


def _as_dt(d: date) -> datetime:
    return datetime.combine(d, time.min)


async def _next_seq_id(conn: Any, *, lock_key: int, seq_name: str, table: str, pk_col: str) -> int:
    """PK baru dari `personalia.seq_*`, disinkronkan ke MAX bila sequence tertinggal."""
    await conn.execute("SELECT pg_advisory_xact_lock($1)", lock_key)
    max_id = int(await conn.fetchval(f"SELECT COALESCE(MAX({pk_col}), 0) FROM {table}") or 0)
    next_val = int(await conn.fetchval(f"SELECT nextval('{seq_name}')"))
    if next_val <= max_id:
        next_val = max_id + 1
        await conn.fetchval(f"SELECT setval('{seq_name}', $1, true)", next_val)
    return next_val


# ══ Satuan Unit ══════════════════════════════════════════════════════════════

_UNIT_SELECT = """
    SELECT
      u.invunitid AS unit_id,
      u.invunitcode AS inv_unit_code,
      u.invunitname AS inv_unit_name,
      COALESCE(u.status, 'A') AS status
    FROM personalia.inventoryunit u
"""


async def list_units(
    *, search: str | None, status: str, page: int, page_size: int
) -> dict:
    page, page_size = _clamp(page, page_size)
    where = ["1 = 1"]
    params: list[Any] = []
    if status in ("A", "N"):
        params.append(status)
        where.append(f"COALESCE(u.status, 'A') = ${len(params)}")
    if search and search.strip():
        params.append(f"%{_escape_like(search.strip().lower())}%")
        where.append(
            f"(LOWER(u.invunitcode) LIKE ${len(params)} ESCAPE '\\' "
            f"OR LOWER(u.invunitname) LIKE ${len(params)} ESCAPE '\\')"
        )
    where_sql = " AND ".join(where)
    async with _db.get_pool().acquire() as conn:
        total = int(
            await conn.fetchval(
                f"SELECT COUNT(*) FROM personalia.inventoryunit u WHERE {where_sql}", *params
            )
            or 0
        )
        rows = await conn.fetch(
            f"{_UNIT_SELECT} WHERE {where_sql} ORDER BY u.invunitcode, u.invunitid "
            f"LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}",
            *params,
            page_size,
            (page - 1) * page_size,
        )
    return _paged([dict(r) for r in rows], total, page, page_size)


async def lookup_units() -> list[dict]:
    async with _db.get_pool().acquire() as conn:
        rows = await conn.fetch(
            f"{_UNIT_SELECT} WHERE COALESCE(u.status, 'A') = 'A' ORDER BY u.invunitcode, u.invunitid"
        )
    return [dict(r) for r in rows]


async def _get_unit(conn: Any, unit_id: int, *, lock: bool = False) -> dict | None:
    sql = f"{_UNIT_SELECT} WHERE u.invunitid = $1"
    if lock:
        sql += " FOR UPDATE OF u"
    row = await conn.fetchrow(sql, unit_id)
    return dict(row) if row else None


async def _unit_code_taken(conn: Any, code: str, name: str, exclude_id: int | None) -> bool:
    """Duplikat = kombinasi kode + nama (case/trim-insensitive).

    Data legacy memakai kode satuan berulang dengan nama berbeda (mis. 11x `PCS`), jadi
    kode saja bukan kunci unik; yang ditolak hanya entri yang benar-benar kembar.
    """
    sql = (
        "SELECT 1 FROM personalia.inventoryunit "
        "WHERE UPPER(TRIM(invunitcode)) = $1 AND UPPER(TRIM(invunitname)) = $2"
    )
    params: list[Any] = [code.strip().upper(), name.strip().upper()]
    if exclude_id is not None:
        sql += " AND invunitid <> $3"
        params.append(exclude_id)
    return await conn.fetchrow(sql + " LIMIT 1", *params) is not None


async def create_unit(body: UnitBody, *, actor: str) -> dict:
    require_actor(actor, "inputuser")
    code = body.inv_unit_code.strip().upper()
    try:
        async with _db.transaction() as conn:
            await conn.execute("SELECT pg_advisory_xact_lock($1)", LOCK_INVENTORYUNIT + 1000)
            if await _unit_code_taken(conn, code, body.inv_unit_name, None):
                raise _conflict(f"Satuan '{code}' dengan nama yang sama sudah ada", "DUPLICATE_CODE")
            new_id = await _next_seq_id(
                conn,
                lock_key=LOCK_INVENTORYUNIT,
                seq_name="personalia.seq_inventoryunit",
                table="personalia.inventoryunit",
                pk_col="invunitid",
            )
            await conn.execute(
                "INSERT INTO personalia.inventoryunit (invunitid, invunitcode, invunitname, status) "
                "VALUES ($1, $2, $3, 'A')",
                new_id,
                code,
                body.inv_unit_name,
            )
            return await _get_unit(conn, new_id) or {}
    except asyncpg.UniqueViolationError:
        raise _conflict(f"Satuan '{code}' dengan nama yang sama sudah ada", "DUPLICATE_CODE")


async def update_unit(unit_id: int, body: UnitBody, *, actor: str) -> dict:
    require_actor(actor, "edituser")
    code = body.inv_unit_code.strip().upper()
    try:
        async with _db.transaction() as conn:
            await conn.execute("SELECT pg_advisory_xact_lock($1)", LOCK_INVENTORYUNIT + 1000)
            if not await _get_unit(conn, unit_id, lock=True):
                raise _not_found("Satuan tidak ditemukan")
            if await _unit_code_taken(conn, code, body.inv_unit_name, unit_id):
                raise _conflict(f"Satuan '{code}' dengan nama yang sama sudah ada", "DUPLICATE_CODE")
            await conn.execute(
                "UPDATE personalia.inventoryunit SET invunitcode = $2, invunitname = $3 "
                "WHERE invunitid = $1",
                unit_id,
                code,
                body.inv_unit_name,
            )
            return await _get_unit(conn, unit_id) or {}
    except asyncpg.UniqueViolationError:
        raise _conflict(f"Satuan '{code}' dengan nama yang sama sudah ada", "DUPLICATE_CODE")


async def set_unit_status(unit_id: int, status: str, *, actor: str) -> dict:
    require_actor(actor, "edituser")
    if status not in ("A", "N"):
        raise _invalid("Status harus 'A' atau 'N'")
    async with _db.transaction() as conn:
        if not await _get_unit(conn, unit_id, lock=True):
            raise _not_found("Satuan tidak ditemukan")
        if status == "N":
            used = await conn.fetchrow(
                "SELECT 1 FROM personalia.inventory WHERE invunitid = $1 LIMIT 1", unit_id
            )
            if used:
                raise _conflict(
                    "Satuan masih dipakai oleh data ATK — tidak dapat dinonaktifkan", "IN_USE"
                )
        await conn.execute(
            "UPDATE personalia.inventoryunit SET status = $2 WHERE invunitid = $1", unit_id, status
        )
        return await _get_unit(conn, unit_id) or {}


# ══ Master ATK + stok cabang ═════════════════════════════════════════════════


def _item_select(branch_param: str | None) -> str:
    """SELECT item + stok. Filter cabang di kondisi JOIN (parameter `$1` bila ada)."""
    join_branch = f" AND s.branchcode = {branch_param}" if branch_param else ""
    return f"""
    SELECT
      i.invid AS inv_id,
      i.invcode AS inv_code,
      i.invname AS inv_name,
      i.invunitid AS inv_unit_id,
      u.invunitcode AS unit_code,
      u.invunitname AS unit_name,
      COALESCE(SUM(s.qty), 0) AS stock_qty
    FROM personalia.inventory i
    LEFT JOIN personalia.inventoryunit u ON u.invunitid = i.invunitid
    LEFT JOIN personalia.inventorystock s ON s.invid = i.invid{join_branch}
    """


_ITEM_GROUP = " GROUP BY i.invid, i.invcode, i.invname, i.invunitid, u.invunitcode, u.invunitname"


def _item_row(r: Any, branch: str | None) -> dict:
    d = dict(r)
    d["stock_qty"] = _num(d.get("stock_qty"))
    d["branch_code"] = branch
    return d


async def list_items(
    *, search: str | None, branch: str | None, page: int, page_size: int
) -> dict:
    page, page_size = _clamp(page, page_size)
    branch = _norm_branch(branch)
    params: list[Any] = []
    if branch:
        params.append(branch)
    where = ["i.invtype = 'N'"]
    count_params: list[Any] = []
    if search and search.strip():
        params.append(f"%{_escape_like(search.strip().lower())}%")
        count_params.append(params[-1])
        where.append(
            f"(LOWER(i.invcode) LIKE ${len(params)} ESCAPE '\\' "
            f"OR LOWER(i.invname) LIKE ${len(params)} ESCAPE '\\')"
        )
    # count: search param index berbeda (tanpa branch)
    count_where = ["i.invtype = 'N'"]
    if count_params:
        count_where.append(
            "(LOWER(i.invcode) LIKE $1 ESCAPE '\\' OR LOWER(i.invname) LIKE $1 ESCAPE '\\')"
        )
    sql = _item_select("$1" if branch else None) + " WHERE " + " AND ".join(where) + _ITEM_GROUP
    async with _db.get_pool().acquire() as conn:
        total = int(
            await conn.fetchval(
                "SELECT COUNT(*) FROM personalia.inventory i WHERE " + " AND ".join(count_where),
                *count_params,
            )
            or 0
        )
        rows = await conn.fetch(
            f"{sql} ORDER BY i.invname, i.invid LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}",
            *params,
            page_size,
            (page - 1) * page_size,
        )
    return _paged([_item_row(r, branch) for r in rows], total, page, page_size)


async def lookup_items(*, branch: str | None) -> list[dict]:
    """ATK aktif beserta stok cabang scope — field minimal untuk grid input transaksi."""
    branch = _norm_branch(branch)
    params: list[Any] = [branch] if branch else []
    sql = (
        _item_select("$1" if branch else None)
        + " WHERE i.invtype = 'N' AND COALESCE(u.status, 'A') = 'A'"
        + _ITEM_GROUP
        + " ORDER BY i.invname, i.invid"
    )
    async with _db.get_pool().acquire() as conn:
        rows = await conn.fetch(sql, *params)
    out = []
    for r in rows:
        d = _item_row(r, branch)
        out.append(
            {
                "inv_id": d["inv_id"],
                "inv_code": d["inv_code"],
                "inv_name": d["inv_name"],
                "unit_code": d["unit_code"],
                "stock_qty": d["stock_qty"],
            }
        )
    return out


async def get_item(inv_id: int, *, branch: str | None) -> dict | None:
    """Detail ATK + stok pada cabang scope. `branch` dari scope_branch/resolve (bukan client)."""
    branch = _norm_branch(branch)
    params: list[Any] = [inv_id]
    if branch:
        params.append(branch)
    sql = (
        _item_select("$2" if branch else None)
        + " WHERE i.invtype = 'N' AND i.invid = $1"
        + _ITEM_GROUP
    )
    async with _db.get_pool().acquire() as conn:
        row = await conn.fetchrow(sql, *params)
    return _item_row(row, branch) if row else None


async def _item_code_taken(conn: Any, code: str, name: str, exclude_id: int | None) -> bool:
    """Duplikat = kombinasi kode + nama (case/trim-insensitive).

    Di legacy `invcode` adalah kode kategori (mis. `BLPN` untuk 4 jenis bolpoin), bukan
    kunci unik; menolak kode saja akan memblokir edit item legacy & pola input yang sah.
    """
    sql = (
        "SELECT 1 FROM personalia.inventory WHERE invtype = 'N' "
        "AND UPPER(TRIM(invcode)) = $1 AND UPPER(TRIM(invname)) = $2"
    )
    params: list[Any] = [code.strip().upper(), name.strip().upper()]
    if exclude_id is not None:
        sql += " AND invid <> $3"
        params.append(exclude_id)
    return await conn.fetchrow(sql + " LIMIT 1", *params) is not None


async def _require_active_unit(conn: Any, unit_id: int) -> None:
    unit = await _get_unit(conn, unit_id)
    if not unit:
        raise _invalid("Satuan tidak ditemukan")
    if unit["status"] != "A":
        raise _invalid("Satuan tidak aktif")


async def create_item(body: ItemBody, *, actor: str, branch: str) -> dict:
    require_actor(actor, "inputuser")
    branch = _need_branch(branch)
    try:
        async with _db.transaction() as conn:
            await conn.execute("SELECT pg_advisory_xact_lock($1)", LOCK_INVENTORY + 1000)
            if await _item_code_taken(conn, body.inv_code, body.inv_name, None):
                raise _conflict(f"ATK '{body.inv_code}' dengan nama yang sama sudah ada", "DUPLICATE_CODE")
            await _require_active_unit(conn, body.inv_unit_id)
            inv_id = await _next_seq_id(
                conn,
                lock_key=LOCK_INVENTORY,
                seq_name="personalia.seq_inventory",
                table="personalia.inventory",
                pk_col="invid",
            )
            await conn.execute(
                "INSERT INTO personalia.inventory (invid, invcode, invname, invtype, invunitid) "
                "VALUES ($1, $2, $3, 'N', $4)",
                inv_id,
                body.inv_code,
                body.inv_name,
                body.inv_unit_id,
            )
            # Stok awal cabang dengan branchcode benar (bug legacy `Branch_Code` diperbaiki).
            await _ensure_stock_row(conn, inv_id, branch)
    except asyncpg.UniqueViolationError:
        raise _conflict(f"ATK '{body.inv_code}' dengan nama yang sama sudah ada", "DUPLICATE_CODE")
    return await get_item(inv_id, branch=branch) or {}


async def update_item(inv_id: int, body: ItemBody, *, actor: str, branch: str | None) -> dict:
    require_actor(actor, "edituser")
    try:
        async with _db.transaction() as conn:
            await conn.execute("SELECT pg_advisory_xact_lock($1)", LOCK_INVENTORY + 1000)
            row = await conn.fetchrow(
                "SELECT invid FROM personalia.inventory WHERE invid = $1 AND invtype = 'N' "
                "FOR UPDATE",
                inv_id,
            )
            if not row:
                raise _not_found("ATK tidak ditemukan")
            if await _item_code_taken(conn, body.inv_code, body.inv_name, inv_id):
                raise _conflict(f"ATK '{body.inv_code}' dengan nama yang sama sudah ada", "DUPLICATE_CODE")
            await _require_active_unit(conn, body.inv_unit_id)
            await conn.execute(
                "UPDATE personalia.inventory SET invcode = $2, invname = $3, invunitid = $4 "
                "WHERE invid = $1 AND invtype = 'N'",
                inv_id,
                body.inv_code,
                body.inv_name,
                body.inv_unit_id,
            )
    except asyncpg.UniqueViolationError:
        raise _conflict(f"ATK '{body.inv_code}' dengan nama yang sama sudah ada", "DUPLICATE_CODE")
    return await get_item(inv_id, branch=branch) or {}


# ══ Stok ═════════════════════════════════════════════════════════════════════

_LOCK_STOCK_SQL = (
    "SELECT invstockid, qty FROM personalia.inventorystock "
    "WHERE invid = $1 AND branchcode = $2 ORDER BY invstockid LIMIT 1 FOR UPDATE"
)


async def _ensure_stock_row(conn: Any, inv_id: int, branch: str) -> None:
    """Buat baris stok (inv_id, branch) qty=0 bila belum ada — aman dari race.

    Advisory lock per (branch, inv_id) + `WHERE NOT EXISTS` bekerja dengan maupun tanpa
    UNIQUE (invid, branchcode) dari migration 002.
    """
    await conn.fetchval(
        "SELECT pg_advisory_xact_lock(hashtextextended($1, 0))", f"atk-stock:{branch}:{inv_id}"
    )
    exists = await conn.fetchrow(
        "SELECT 1 FROM personalia.inventorystock WHERE invid = $1 AND branchcode = $2 LIMIT 1",
        inv_id,
        branch,
    )
    if exists:
        return
    stock_id = await _next_seq_id(
        conn,
        lock_key=LOCK_INVENTORYSTOCK,
        seq_name="personalia.seq_inventorystock",
        table="personalia.inventorystock",
        pk_col="invstockid",
    )
    await conn.execute(
        "INSERT INTO personalia.inventorystock (invstockid, invid, branchcode, qty) "
        "SELECT CAST($1 AS INTEGER), CAST($2 AS INTEGER), CAST($3 AS VARCHAR), 0 "
        "WHERE NOT EXISTS (SELECT 1 FROM personalia.inventorystock "
        "WHERE invid = CAST($2 AS INTEGER) AND branchcode = CAST($3 AS VARCHAR))",
        stock_id,
        inv_id,
        branch,
    )


async def _lock_stocks(conn: Any, inv_ids: set[int], branch: str) -> dict[int, dict]:
    """Kunci baris stok `(inv_id, branch)` terurut `invid ASC` (cegah deadlock).

    Baris yang belum ada dibuat dulu (qty 0) lalu dikunci. Return {inv_id: {id, qty}}.
    """
    # Fase 1: buat semua baris yang belum ada SEBELUM mengunci baris apa pun.
    # `_ensure_stock_row` mengambil advisory lock global (seq inventorystock); bila itu
    # terjadi setelah sebagian row lock dipegang, dua transaksi bisa saling tunggu (40P01).
    # Urutan lock tetap: advisory stok → row lock invid ASC → txno → seq transaksi.
    for inv_id in sorted(inv_ids):
        await _ensure_stock_row(conn, inv_id, branch)
    # Fase 2: kunci baris terurut invid ASC.
    locked: dict[int, dict] = {}
    for inv_id in sorted(inv_ids):
        row = await conn.fetchrow(_LOCK_STOCK_SQL, inv_id, branch)
        if row is None:  # pragma: no cover - defensif
            raise StationeryError(500, "INTERNAL_ERROR", "Baris stok tidak dapat dibuat")
        locked[inv_id] = {"id": row["invstockid"], "qty": _dec(row["qty"])}
    return locked


async def _load_atk(conn: Any, inv_ids: set[int]) -> dict[int, dict]:
    """Pastikan semua inv_id adalah ATK (invtype='N'); return {inv_id: {code, name}}."""
    rows = await conn.fetch(
        "SELECT invid, invcode, invname FROM personalia.inventory "
        "WHERE invtype = 'N' AND invid = ANY($1)",
        sorted(inv_ids),
    )
    found = {r["invid"]: {"code": r["invcode"], "name": r["invname"]} for r in rows}
    missing = sorted(inv_ids - set(found))
    if missing:
        raise _invalid(f"ATK tidak ditemukan: {', '.join(str(i) for i in missing)}")
    return found


# ══ Transaksi ════════════════════════════════════════════════════════════════


def _validate_body(kind: TxKind, body: TxBody) -> None:
    if not body.items:
        raise _invalid("Item transaksi tidak boleh kosong")
    seen: set[int] = set()
    for it in body.items:
        if it.inv_id in seen:
            raise _invalid("Barang tidak boleh duplikat dalam satu transaksi")
        seen.add(it.inv_id)
        q = it.qty
        if not isinstance(q, Decimal) or not q.is_finite():
            raise _invalid("Jumlah tidak valid")
        if kind.direction == "set":
            if q < 0:
                raise _invalid("Jumlah fisik stock opname tidak boleh negatif")
        elif q <= 0:
            raise _invalid("Jumlah harus lebih besar dari 0")
    if kind.trans_type == "R" and not (body.receive_by or "").strip():
        raise _invalid("Penerima wajib diisi")


def _qty_before_int(q: Decimal) -> int:
    return int(q.to_integral_value(rounding=ROUND_HALF_UP))


async def _last_opname_date(conn: Any, branch: str) -> date | None:
    v = await conn.fetchval(
        "SELECT CAST(MAX(t.transactiondate) AS DATE) FROM personalia.transaction t "
        "JOIN personalia.inventorytransaction it ON it.transactionid = t.transactionid "
        "WHERE t.transactiontype = 'I' AND it.invtranstype = 'S' AND t.branchcode = $1",
        branch,
    )
    if isinstance(v, datetime):
        return v.date()
    return v


def _to_date(v: Any) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v)[:10])


def _edit_block_reason(
    kind: TxKind, tx_date: date, last_opname: date | None
) -> str | None:
    if kind.direction == "set":
        return "Stock Opname tidak dapat diubah — koreksi dengan membuat Stock Opname baru"
    if last_opname is not None and tx_date <= last_opname:
        return (
            f"Transaksi bertanggal {tx_date.isoformat()} tidak dapat diubah karena sudah "
            f"dilewati Stock Opname tanggal {last_opname.isoformat()}"
        )
    return None


def _create_block_reason(
    kind: TxKind, tx_date: date, last_opname: date | None
) -> str | None:
    """Transaksi baru tidak boleh bertanggal sebelum Stock Opname terakhir cabang.

    Hari yang sama diizinkan: Rekap memakai batas `transactionid` opname sehingga
    transaksi setelah opname di hari yang sama tidak double-count. Opname baru yang
    bertanggal mundur akan menimpa stok terkini dengan angka lampau → ditolak.
    """
    if last_opname is not None and tx_date < last_opname:
        label = "Stock Opname" if kind.direction == "set" else "Transaksi"
        return (
            f"{label} bertanggal {tx_date.isoformat()} tidak dapat dibuat karena sebelum "
            f"Stock Opname terakhir tanggal {last_opname.isoformat()}"
        )
    return None


async def _next_transaction_no(conn: Any, branch: str) -> str:
    """Nomor `{YYYY}{M}.{Branch}.{0000001}` via personalia.custom_idgen (idname='TRANSACTION').

    Parity `InventoryScp.py:GenerateTransactionNo`: prefix dari **tanggal input**
    (jam server DB, sama dengan kolom `inputdate`), bukan `transaction_date`; bulan tanpa nol.
    """
    input_date = _to_date(await conn.fetchval("SELECT CAST(LOCALTIMESTAMP AS DATE)"))
    idcode = f"{input_date.year}{input_date.month}.{branch}"
    await conn.fetchval(
        "SELECT pg_advisory_xact_lock(hashtextextended($1, 0))", f"atk-txno:{idcode}"
    )
    row = await conn.fetchrow(
        "SELECT last_id FROM personalia.custom_idgen WHERE idname = 'TRANSACTION' "
        "AND idcode = $1 FOR UPDATE",
        idcode,
    )
    if row:
        seq = int(row["last_id"] or 0) + 1
        await conn.execute(
            "UPDATE personalia.custom_idgen SET last_id = $2 "
            "WHERE idname = 'TRANSACTION' AND idcode = $1",
            idcode,
            seq,
        )
    else:
        seq = 1
        await conn.execute(
            "INSERT INTO personalia.custom_idgen (idname, idcode, last_id, locked) "
            "VALUES ('TRANSACTION', $1, 1, 'F')",
            idcode,
        )
    return f"{idcode}.{seq:07d}"


async def _insert_items(
    conn: Any,
    kind: TxKind,
    tx_id: int,
    branch: str,
    items: list,
    stocks: dict[int, dict],
    qty_before: dict[int, Decimal],
) -> None:
    for it in items:
        item_id = await _next_seq_id(
            conn,
            lock_key=LOCK_TRANSACTIONITEM,
            seq_name="personalia.seq_transactionitem",
            table="personalia.transactionitem",
            pk_col="transactionitemid",
        )
        await conn.execute(
            "INSERT INTO personalia.transactionitem "
            "(transactionitemid, transactionitemtype, branchcode, description, transactionid) "
            "VALUES ($1, 'I', $2, $3, $4)",
            item_id,
            branch,
            it.description,
            tx_id,
        )
        qb = _qty_before_int(qty_before[it.inv_id]) if kind.direction == "set" else None
        await conn.execute(
            "INSERT INTO personalia.inventorytransactionitem "
            "(transactionitemid, qty, invtransitemtype, invid, invintransitemtype, "
            "invouttransitemtype, invstockid, qtybefore) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)",
            item_id,
            it.qty,
            kind.item_type,
            it.inv_id,
            kind.in_sub,
            kind.out_sub,
            stocks[it.inv_id]["id"],
            qb,
        )


def _delta(kind: TxKind, qty: Decimal) -> Decimal:
    return qty if kind.direction == "in" else -qty


async def _write_stock(conn: Any, stock_id: int, new_qty: Decimal) -> None:
    await conn.execute(
        "UPDATE personalia.inventorystock SET qty = $2 WHERE invstockid = $1",
        stock_id,
        float(new_qty),
    )


def _insufficient(atk: dict, available: Decimal, needed: Decimal) -> StationeryError:
    return _invalid(
        f"Stok {atk['code']} tidak mencukupi (tersedia {available.normalize():f}, "
        f"dibutuhkan {needed.normalize():f})",
        "INSUFFICIENT_STOCK",
    )


async def create_transaction(tx_type: str, body: TxBody, *, actor: str, branch: str) -> dict:
    kind = get_kind(tx_type)
    actor = require_actor(actor, "inputuser")
    branch = _need_branch(branch)
    _validate_body(kind, body)
    inv_ids = {it.inv_id for it in body.items}

    async with _db.transaction() as conn:
        atk = await _load_atk(conn, inv_ids)
        stocks = await _lock_stocks(conn, inv_ids, branch)
        # Tolak transaksi bertanggal mundur sebelum Stock Opname terakhir cabang
        # (dicek setelah lock stok agar opname yang commit lebih dulu terlihat).
        reason = _create_block_reason(kind, body.transaction_date, await _last_opname_date(conn, branch))
        if reason:
            raise _conflict(reason, "OPNAME_LOCKED")
        qty_before: dict[int, Decimal] = {}
        new_qty: dict[int, Decimal] = {}
        for it in body.items:
            cur = stocks[it.inv_id]["qty"]
            qty_before[it.inv_id] = cur
            if kind.direction == "set":
                new_qty[it.inv_id] = it.qty
            else:
                nq = cur + _delta(kind, it.qty)
                if nq < 0:
                    raise _insufficient(atk[it.inv_id], cur, it.qty)
                new_qty[it.inv_id] = nq

        tx_no = await _next_transaction_no(conn, branch)
        tx_id = await _next_seq_id(
            conn,
            lock_key=LOCK_TRANSACTION,
            seq_name="personalia.seq_transaction",
            table="personalia.transaction",
            pk_col="transactionid",
        )
        await conn.execute(
            "INSERT INTO personalia.transaction (transactionid, transactiondate, inputdate, "
            "inputuser, transactiontype, transactionno, description, branchcode) "
            "VALUES ($1, $2, LOCALTIMESTAMP, $3, 'I', $4, $5, $6)",
            tx_id,
            _as_dt(body.transaction_date),
            actor,
            tx_no,
            body.description,
            branch,
        )
        await conn.execute(
            "INSERT INTO personalia.inventorytransaction "
            "(transactionid, invtranstype, ponumber, receiveby) VALUES ($1, $2, $3, $4)",
            tx_id,
            kind.trans_type,
            body.po_number if kind.trans_type == "R" else None,
            body.receive_by if kind.trans_type == "R" else None,
        )
        await _insert_items(conn, kind, tx_id, branch, body.items, stocks, qty_before)
        for inv_id in sorted(new_qty):
            await _write_stock(conn, stocks[inv_id]["id"], new_qty[inv_id])

    detail = await get_transaction(tx_type, tx_id, scope_branch=branch)
    return detail or {"transaction_id": tx_id, "transaction_no": tx_no}


_HEADER_SELECT = """
    SELECT
      t.transactionid AS transaction_id,
      t.transactionno AS transaction_no,
      CAST(CAST(t.transactiondate AS DATE) AS VARCHAR) AS transaction_date,
      t.branchcode AS branch_code,
      it.ponumber AS po_number,
      it.receiveby AS receive_by,
      t.description AS description,
      t.inputuser AS input_user
    FROM personalia.transaction t
    JOIN personalia.inventorytransaction it ON it.transactionid = t.transactionid
    WHERE t.transactiontype = 'I' AND it.invtranstype = $1
"""


async def list_transactions(
    tx_type: str,
    *,
    date_from: date | None,
    date_to: date | None,
    search: str | None,
    branch: str | None,
    scope_branch: str | None,
    page: int,
    page_size: int,
) -> dict:
    kind = get_kind(tx_type)
    page, page_size = _clamp(page, page_size)
    from_sql = (
        "FROM personalia.transaction t "
        "JOIN personalia.inventorytransaction it ON it.transactionid = t.transactionid "
        "WHERE t.transactiontype = 'I' AND it.invtranstype = $1"
    )
    params: list[Any] = [kind.trans_type]
    sql = from_sql
    sql, params = add_branch_filter(sql, params, "t.branchcode", _norm_branch(scope_branch))
    sql, params = add_branch_filter(sql, params, "t.branchcode", _norm_branch(branch))
    if date_from:
        params.append(date_from)
        sql += f" AND CAST(t.transactiondate AS DATE) >= ${len(params)}"
    if date_to:
        params.append(date_to)
        sql += f" AND CAST(t.transactiondate AS DATE) <= ${len(params)}"
    if search and search.strip():
        params.append(f"%{_escape_like(search.strip().lower())}%")
        n = len(params)
        sql += (
            f" AND (LOWER(COALESCE(t.transactionno, '')) LIKE ${n} ESCAPE '\\' "
            f"OR LOWER(COALESCE(it.ponumber, '')) LIKE ${n} ESCAPE '\\' "
            f"OR LOWER(COALESCE(it.receiveby, '')) LIKE ${n} ESCAPE '\\' "
            f"OR LOWER(COALESCE(t.description, '')) LIKE ${n} ESCAPE '\\')"
        )
    select = """
      SELECT
        t.transactionid AS transaction_id,
        t.transactionno AS transaction_no,
        CAST(CAST(t.transactiondate AS DATE) AS VARCHAR) AS transaction_date,
        t.branchcode AS branch_code,
        it.ponumber AS po_number,
        it.receiveby AS receive_by,
        t.description AS description,
        t.inputuser AS input_user,
        (SELECT COUNT(*) FROM personalia.transactionitem ti
          WHERE ti.transactionid = t.transactionid AND ti.transactionitemtype = 'I') AS item_count,
        (SELECT COALESCE(SUM(x.qty), 0) FROM personalia.transactionitem ti
          JOIN personalia.inventorytransactionitem x ON x.transactionitemid = ti.transactionitemid
          WHERE ti.transactionid = t.transactionid AND ti.transactionitemtype = 'I') AS total_qty
    """
    async with _db.get_pool().acquire() as conn:
        total = int(await conn.fetchval(f"SELECT COUNT(*) {sql}", *params) or 0)
        rows = await conn.fetch(
            f"{select} {sql} ORDER BY t.transactiondate DESC, t.transactionid DESC "
            f"LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}",
            *params,
            page_size,
            (page - 1) * page_size,
        )
    out = []
    for r in rows:
        d = dict(r)
        d["item_count"] = int(d.get("item_count") or 0)
        d["total_qty"] = _num(d.get("total_qty"))
        out.append(d)
    return _paged(out, total, page, page_size)


async def _fetch_header(
    conn: Any, kind: TxKind, tx_id: int, scope_branch: str | None, *, lock: bool = False
) -> dict | None:
    """Header transaksi: wajib cocok invtranstype (cross-type → None) & scope cabang."""
    sql, params = add_branch_filter(
        _HEADER_SELECT + " AND t.transactionid = $2", [kind.trans_type, tx_id],
        "t.branchcode", _norm_branch(scope_branch),
    )
    if lock:
        sql += " FOR UPDATE OF t"
    row = await conn.fetchrow(sql, *params)
    return dict(row) if row else None


_ITEMS_SQL = """
    SELECT
      x.invid AS inv_id,
      i.invcode AS inv_code,
      i.invname AS inv_name,
      u.invunitcode AS unit_code,
      x.qty AS qty,
      x.qtybefore AS qty_before,
      ti.description AS description,
      ti.transactionitemid AS transaction_item_id
    FROM personalia.transactionitem ti
    JOIN personalia.inventorytransactionitem x ON x.transactionitemid = ti.transactionitemid
    LEFT JOIN personalia.inventory i ON i.invid = x.invid
    LEFT JOIN personalia.inventoryunit u ON u.invunitid = i.invunitid
    WHERE ti.transactionid = $1 AND ti.transactionitemtype = 'I'
    ORDER BY ti.transactionitemid
"""


async def get_transaction(
    tx_type: str, tx_id: int, *, scope_branch: str | None
) -> dict | None:
    kind = get_kind(tx_type)
    async with _db.get_pool().acquire() as conn:
        header = await _fetch_header(conn, kind, tx_id, scope_branch)
        if not header:
            return None
        item_rows = await conn.fetch(_ITEMS_SQL, tx_id)
        last_opname = (
            await _last_opname_date(conn, header["branch_code"])
            if kind.direction != "set"
            else None
        )
    items = []
    for r in item_rows:
        d = dict(r)
        d.pop("transaction_item_id", None)
        d["qty"] = _num(d["qty"])
        d["qty_before"] = None if d.get("qty_before") is None else _num(d["qty_before"])
        items.append(d)
    header["items"] = items
    header["item_count"] = len(items)
    header["total_qty"] = sum(i["qty"] for i in items)
    reason = _edit_block_reason(kind, _to_date(header["transaction_date"]), last_opname)
    header["editable"] = reason is None
    header["not_editable_reason"] = reason
    return header


async def update_transaction(
    tx_type: str, tx_id: int, body: TxBody, *, actor: str, scope_branch: str | None
) -> dict:
    kind = get_kind(tx_type)
    actor = require_actor(actor, "edituser")
    async with _db.transaction() as conn:
        header = await _fetch_header(conn, kind, tx_id, scope_branch, lock=True)
        if not header:
            raise _not_found("Transaksi tidak ditemukan")
        if kind.direction == "set":
            raise _conflict(
                "Stock Opname tidak dapat diubah — koreksi dengan membuat Stock Opname baru",
                "IMMUTABLE",
            )
        _validate_body(kind, body)
        branch = header["branch_code"]  # cabang dari DB, bukan dari body
        old_date = _to_date(header["transaction_date"])
        old_items = [dict(r) for r in await conn.fetch(_ITEMS_SQL, tx_id)]

        old_ids = {int(r["inv_id"]) for r in old_items}
        new_ids = {it.inv_id for it in body.items}
        atk = await _load_atk(conn, new_ids)
        # Kunci stok (gabungan lama+baru) terurut invid ASC SEBELUM cek opname:
        # opname yang commit lebih dulu menahan lock yang sama → terlihat di cek berikut.
        stocks = await _lock_stocks(conn, old_ids | new_ids, branch)

        last_opname = await _last_opname_date(conn, branch)
        for d in (old_date, body.transaction_date):
            reason = _edit_block_reason(kind, d, last_opname)
            if reason:
                raise _conflict(reason, "OPNAME_LOCKED")

        net: dict[int, Decimal] = {i: Decimal("0") for i in old_ids | new_ids}
        for r in old_items:  # reverse item lama
            net[int(r["inv_id"])] -= _delta(kind, _dec(r["qty"]))
        for it in body.items:  # apply item baru
            net[it.inv_id] += _delta(kind, it.qty)

        final: dict[int, Decimal] = {}
        for inv_id in sorted(net):
            cur = stocks[inv_id]["qty"]
            nq = cur + net[inv_id]
            if nq < 0:
                info = atk.get(inv_id) or {"code": str(inv_id)}
                if inv_id not in atk:
                    row = next((r for r in old_items if int(r["inv_id"]) == inv_id), None)
                    info = {"code": (row or {}).get("inv_code") or str(inv_id)}
                raise _insufficient(info, cur, max(-net[inv_id], Decimal("0")))
            final[inv_id] = nq

        await conn.execute(
            "DELETE FROM personalia.inventorytransactionitem WHERE transactionitemid IN "
            "(SELECT transactionitemid FROM personalia.transactionitem "
            "WHERE transactionid = $1 AND transactionitemtype = 'I')",
            tx_id,
        )
        await conn.execute(
            "DELETE FROM personalia.transactionitem "
            "WHERE transactionid = $1 AND transactionitemtype = 'I'",
            tx_id,
        )
        await conn.execute(
            "UPDATE personalia.transaction SET transactiondate = $2, editdate = LOCALTIMESTAMP, "
            "edituser = $3, description = $4 WHERE transactionid = $1 AND transactiontype = 'I'",
            tx_id,
            _as_dt(body.transaction_date),
            actor,
            body.description,
        )
        if kind.trans_type == "R":
            await conn.execute(
                "UPDATE personalia.inventorytransaction SET ponumber = $2, receiveby = $3 "
                "WHERE transactionid = $1",
                tx_id,
                body.po_number,
                body.receive_by,
            )
        await _insert_items(conn, kind, tx_id, branch, body.items, stocks, {})
        for inv_id in sorted(final):
            if net[inv_id] != 0:
                await _write_stock(conn, stocks[inv_id]["id"], final[inv_id])

    detail = await get_transaction(tx_type, tx_id, scope_branch=branch)
    return detail or {"transaction_id": tx_id}
