"""Otorisasi Penggajian — `hr_payroll_param` & `hr_salary_slip` via save-and-submit (Grup 7, ADR-0003, contract.md §1).

Alur (pola `hr/employees/authorization.py`):
  1. `*_submit_guard` (core memanggilnya SEBELUM payload dipersist): validasi penuh di server, hold guard
     (satu submission PENDING/PROCESSING per objek, advisory lock), lalu MENGGANTI isi `payload` dengan
     payload kanonik. Slip: item & total DIHITUNG ULANG server (nilai klien hanya override item, divalidasi).
  2. Approver (menu `hr.approval.payroll_param` / `hr.approval.salary_slip`; maker != checker ditegakkan core)
     → `dispatch_*` MENGHITUNG ULANG lalu menulis dalam SATU transaksi.

Tanpa `ENTITY_TRANSACTION_CODE` (selalu PENDING). Tanpa posting GL (`transaction.*`).
Slip yang sudah tercatat TERKUNCI: tidak ada aksi edit; duplikat periode → 409.
Tidak ada logger yang mencetak nominal gaji / rekening / rincian komponen.
"""

from __future__ import annotations

import math
import re
from contextlib import asynccontextmanager
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, AsyncIterator

from fastapi import HTTPException

from app.modules.hr.errors import HrError
from app.modules.hr.payroll import formula as fx
from app.modules.hr.payroll import repo
from app.modules.hr.payroll import service as payroll
from app.modules.hr.payroll.schema import (
    ACTIVE_FLAGS, DIRECTIONS, ITEM_TYPES, MAX_FORMULA_STORED, MAX_MONEY, MAX_SCHEME_ITEMS, MIN_YEAR,
    PARAM_ACTIONS, PARAM_KINDS, PERIODS,
)
from app.shared.db import execute, fetch_all, fetch_one, transaction
from app.shared.errors import safe_error

ENTITY_PARAM = "hr_payroll_param"
ENTITY_SLIP = "hr_salary_slip"
HOLD_STATUSES = ("PENDING", "PROCESSING")

_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")
_DUMMY_ITEM_NAMES = frozenset({
    "TOTAL PENDAPATAN", "JUMLAH PENGHASILAN", "TOTAL POTONGAN", "JUMLAH POTONGAN", "GAJI BERSIH", "TOTAL GAJI",
})
_ID_LOCK_BASE = 8_007_000  # + indeks alias → kunci advisory unik per tabel (Grup 7)
_ID_SOURCES: dict[str, tuple[str, str, str]] = {
    "salaryhistory": ("personalia.salaryhistory", "salaryhistoryid", "personalia.seq_salaryhistory"),
    "salaryitemhistory": ("personalia.salaryitemhistory", "salaryitemid", "personalia.seq_salaryitemhistory"),
    "salaryitemparameter": (
        "personalia.salaryitemparameter", "salaryitemparameterid", "personalia.seq_salaryitemparameter"),
    "salaryscheme": ("personalia.salaryscheme", "salaryschemeid", "personalia.seq_salaryscheme"),
    "salaryitemscheme": ("personalia.salaryitemscheme", "salaryitemschemeid", "personalia.seq_salaryitemscheme"),
}
_ID_ALIASES = list(_ID_SOURCES)

# kolom identitas objek di payload.data untuk hold guard pada aksi `create` (konstanta, bukan input).
_CREATE_IDENT_FIELD = {
    "group": "parameter_group_id", "item": "parameter_name", "scheme": "scheme_name", "variable": "code",
}


class PayrollValidationError(ValueError):
    """Pesan aman untuk user (lolos `safe_error`); membawa status HTTP & kode."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class PayrollGuardError(HTTPException):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(status, message)
        self.code = code


def _bad(message: str) -> PayrollValidationError:
    return PayrollValidationError(422, "VALIDATION_ERROR", message)


def _conflict(code: str, message: str) -> PayrollValidationError:
    return PayrollValidationError(409, code, message)


def _as_guard(e: Exception) -> PayrollGuardError:
    if isinstance(e, PayrollValidationError):
        return PayrollGuardError(e.status, e.code, e.message)
    if isinstance(e, HrError):
        return PayrollGuardError(e.status, e.code, e.message)
    return PayrollGuardError(422, "VALIDATION_ERROR", safe_error(e))


def _as_validation(e: Exception) -> Exception:
    if isinstance(e, HrError):
        return PayrollValidationError(e.status, e.code, e.message)
    return e


# ── Parser field (murni; pesan TIDAK memuat nilai input) ──────────────────────

def _text(data: dict, key: str, label: str, max_len: int, *, required: bool = False) -> str | None:
    v = data.get(key)
    if v is None or (isinstance(v, str) and not v.strip()):
        if required:
            raise _bad(f"{label} wajib diisi.")
        return None
    if not isinstance(v, str):
        raise _bad(f"{label} harus berupa teks.")
    v = v.strip()
    if len(v) > max_len:
        raise _bad(f"{label} maksimal {max_len} karakter.")
    if _CTRL_RE.search(v):
        raise _bad(f"{label} mengandung karakter tidak valid.")
    return v


def _enum(data: dict, key: str, label: str, allowed: tuple[str, ...], *, default: str | None = None) -> str:
    v = data.get(key)
    if v is None or (isinstance(v, str) and not v.strip()):
        if default is not None:
            return default
        raise _bad(f"{label} wajib diisi.")
    if not isinstance(v, str) or v.strip().upper() not in allowed:
        raise _bad(f"{label} tidak valid.")
    return v.strip().upper()


def _num(v: Any, label: str, *, maximum: float = MAX_MONEY, allow_none: bool = False) -> float | None:
    """Angka finite, 0 ≤ x ≤ maximum, dibulatkan 2 desimal. Bool/NaN/Inf/negatif → 422."""
    if v is None or (isinstance(v, str) and not v.strip()):
        if allow_none:
            return None
        raise _bad(f"{label} wajib diisi.")
    if isinstance(v, bool):
        raise _bad(f"{label} harus berupa angka.")
    try:
        d = Decimal(str(v).strip()) if not isinstance(v, (int, float, Decimal)) else Decimal(str(v))
    except (InvalidOperation, ValueError):
        raise _bad(f"{label} harus berupa angka.") from None
    if not d.is_finite():
        raise _bad(f"{label} harus berupa angka yang valid.")
    f = float(d)
    if not math.isfinite(f):
        raise _bad(f"{label} harus berupa angka yang valid.")
    if f < 0:
        raise _bad(f"{label} tidak boleh negatif.")
    if f > maximum:
        raise _bad(f"{label} melebihi batas.")
    return round(f, 2)


def _int(v: Any, label: str, *, lo: int = 1, hi: int = 2_147_483_647, allow_none: bool = False) -> int | None:
    if v is None or (isinstance(v, str) and not v.strip()):
        if allow_none:
            return None
        raise _bad(f"{label} wajib diisi.")
    if isinstance(v, bool) or isinstance(v, float) and not float(v).is_integer():
        raise _bad(f"{label} harus bilangan bulat.")
    try:
        i = int(str(v).strip()) if not isinstance(v, int) else v
    except ValueError:
        raise _bad(f"{label} harus bilangan bulat.") from None
    if not lo <= i <= hi:
        raise _bad(f"{label} di luar rentang yang diizinkan.")
    return i


def _ident(v: Any, label: str, max_len: int) -> str:
    if not isinstance(v, str) or not v.strip():
        raise _bad(f"{label} wajib diisi.")
    v = v.strip()
    if len(v) > max_len or not _ID_RE.fullmatch(v):
        raise _bad(f"{label} hanya boleh huruf, angka, '-' atau '_' (maks {max_len} karakter).")
    return v


def _formula(data: dict, key: str, label: str) -> str | None:
    v = _text(data, key, label, MAX_FORMULA_STORED)
    if v is None:
        return None
    try:
        fx.validate(v)
    except fx.FormulaError as e:
        raise _bad(f"{label}: {e}") from None
    return v


# ── Parameter: kanonikalisasi (murni, tanpa DB) ───────────────────────────────

def canonicalize_param(payload: dict) -> dict:
    """Payload klien → payload kanonik `{kind, action, target_id, data}`. Gagal → PayrollValidationError."""
    if not isinstance(payload, dict):
        raise _bad("Payload tidak valid.")
    kind = payload.get("kind")
    action = payload.get("action")
    if kind not in PARAM_KINDS:
        raise _bad("Jenis parameter tidak valid.")
    if action not in PARAM_ACTIONS:
        raise _bad("Aksi tidak valid.")
    if action == "set_status" and kind not in ("item", "scheme"):
        raise _bad("Aksi ubah status tidak berlaku untuk jenis ini.")
    raw = payload.get("data")
    data: dict = raw if isinstance(raw, dict) else {}
    if action == "create":
        target: str | int | None = None
    elif kind in ("group", "variable"):
        target = _ident(payload.get("target_id"), "target_id", 20 if kind == "group" else 10)
    else:
        target = _int(payload.get("target_id"), "target_id")
    out: dict[str, Any] = {"kind": kind, "action": action, "target_id": target}
    if action == "delete":
        out["data"] = {}
    elif action == "set_status":
        out["data"] = {"is_active": _enum(data, "is_active", "is_active", ACTIVE_FLAGS)}
    else:
        out["data"] = _BUILDERS[kind](data, action, target)
    return out


def _build_group(data: dict, action: str, target: Any) -> dict:
    if action == "create":
        gid = _ident(data.get("parameter_group_id"), "parameter_group_id", 20)
    else:
        gid = target
        given = data.get("parameter_group_id")
        if given is not None and str(given).strip().upper() != str(target).upper():
            raise _bad("ID grup tidak dapat diubah.")
    return {"parameter_group_id": gid, "description": _text(data, "description", "Keterangan", 200)}


def _build_item(data: dict, action: str, target: Any) -> dict:
    return {
        "parameter_group_id": _ident(data.get("parameter_group_id"), "parameter_group_id", 20),
        "parameter_name": _text(data, "parameter_name", "Nama parameter", 100, required=True),
        "description": _enum(data, "description", "Arah komponen (M/P/M;P)", DIRECTIONS),
        "item_type": _enum(data, "item_type", "Tipe item", ITEM_TYPES, default="F"),
        "default_value": _num(data.get("default_value"), "Nilai default", allow_none=True) or 0.0,
        "period": _enum(data, "period", "Periode", PERIODS, default="B"),
        "default_formula": _formula(data, "default_formula", "Rumus default"),
        "is_active": _enum(data, "is_active", "is_active", ACTIVE_FLAGS, default="T"),
    }


def _build_scheme(data: dict, action: str, target: Any) -> dict:
    items_in = data.get("items")
    if not isinstance(items_in, list) or not items_in:
        raise _bad("Rencana gaji harus memiliki minimal satu item.")
    if len(items_in) > MAX_SCHEME_ITEMS:
        raise _bad(f"Item rencana gaji maksimal {MAX_SCHEME_ITEMS}.")
    items, seen = [], set()
    for idx, it in enumerate(items_in, start=1):
        if not isinstance(it, dict):
            raise _bad(f"Item #{idx} tidak valid.")
        item_id = _int(it.get("item_id"), f"Item #{idx}: item_id", allow_none=True)
        if item_id is not None:
            if item_id in seen:
                raise _bad("item_id ganda pada rencana gaji.")
            seen.add(item_id)
        items.append({
            "item_id": item_id,
            "item_name": _text(it, "item_name", f"Item #{idx}: nama", 50, required=True),
            "description": _enum(it, "description", f"Item #{idx}: arah", DIRECTIONS),
            "item_type": _enum(it, "item_type", f"Item #{idx}: tipe", ITEM_TYPES, default="F"),
            "item_value": _num(it.get("item_value"), f"Item #{idx}: nilai", allow_none=True) or 0.0,
            "formula": _formula(it, "formula", f"Item #{idx}: rumus"),
            "is_active": _enum(it, "is_active", f"Item #{idx}: is_active", ACTIVE_FLAGS, default="T"),
        })
    return {
        "scheme_name": _text(data, "scheme_name", "Nama rencana gaji", 50, required=True),
        "position_id": _ident(data.get("position_id"), "position_id", 50).upper(),
        "is_active": _enum(data, "is_active", "is_active", ACTIVE_FLAGS, default="T"),
        "items": items,
    }


def _build_variable(data: dict, action: str, target: Any) -> dict:
    if action == "create":
        code = _ident(data.get("code"), "code", 10)
    else:
        code = target
        given = data.get("code")
        if given is not None and str(given).strip() != str(target):
            raise _bad("Kode variabel tidak dapat diubah.")
    return {
        "code": code,
        "value": _num(data.get("value"), "Nilai variabel"),
        "description": _text(data, "description", "Keterangan", 60),
    }


_BUILDERS = {"group": _build_group, "item": _build_item, "scheme": _build_scheme, "variable": _build_variable}


# ── Parameter: hold + validasi DB ─────────────────────────────────────────────

def _param_ident(canon: dict) -> tuple[str, bool]:
    if canon["action"] == "create":
        return str(canon["data"][_CREATE_IDENT_FIELD[canon["kind"]]]).upper(), True
    return str(canon["target_id"]).upper(), False


def param_lock_key(canon: dict) -> str:
    ident, is_create = _param_ident(canon)
    return f"hr_payroll_param:{canon['kind']}:{'c' if is_create else 'e'}:{ident}"


async def _pending_param(conn: Any, canon: dict, exclude_id: int | None) -> dict | None:
    ident, is_create = _param_ident(canon)
    sql = (
        "SELECT s.id FROM otorisasi.submission s WHERE s.entity_type = $1 "
        "AND s.status = ANY(CAST($2 AS TEXT[])) AND s.payload->>'kind' = $3 "
        "AND (s.payload->>'action' = 'create') = $4 "
        "AND upper(COALESCE(NULLIF(s.payload->>'target_id', ''), s.payload->'data'->>CAST($5 AS TEXT))) = $6"
    )
    params: list[Any] = [
        ENTITY_PARAM, list(HOLD_STATUSES), canon["kind"], is_create,
        _CREATE_IDENT_FIELD[canon["kind"]], ident,
    ]
    if exclude_id is not None:
        params.append(int(exclude_id))
        sql += f" AND s.id <> ${len(params)}"
    return await fetch_one(sql + " LIMIT 1", *params, conn=conn)


async def _validate_param_db(conn: Any, canon: dict) -> dict:
    """Validasi referensial + kunci baris. Mengganti `target_id` dengan ID aktual (kapitalisasi DB)."""
    kind, action, data = canon["kind"], canon["action"], canon["data"]
    if kind == "group":
        if action == "create":
            if await fetch_one(
                "SELECT 1 AS x FROM personalia.salaryitemparametergroup WHERE upper(parametergroupid) = $1",
                data["parameter_group_id"].upper(), conn=conn,
            ):
                raise _conflict("DUPLICATE", "ID grup parameter sudah digunakan.")
            return canon
        row = await fetch_one(
            "SELECT parametergroupid AS gid FROM personalia.salaryitemparametergroup "
            "WHERE upper(parametergroupid) = $1 FOR UPDATE",
            str(canon["target_id"]).upper(), conn=conn,
        )
        if not row:
            raise PayrollValidationError(404, "NOT_FOUND", "Grup parameter tidak ditemukan.")
        canon["target_id"] = row["gid"]
        if "parameter_group_id" in data:
            data["parameter_group_id"] = row["gid"]
        if action == "delete" and await fetch_one(
            "SELECT 1 AS x FROM personalia.salaryitemparameter WHERE upper(parametergroupid) = $1 LIMIT 1",
            row["gid"].upper(), conn=conn,
        ):
            raise _conflict("IN_USE", "Grup masih dipakai oleh komponen gaji; hapus/pindahkan komponen terlebih dahulu.")
        return canon
    if kind == "item":
        if action in ("create", "edit"):
            grp = await fetch_one(
                "SELECT parametergroupid AS gid FROM personalia.salaryitemparametergroup "
                "WHERE upper(parametergroupid) = $1",
                data["parameter_group_id"].upper(), conn=conn,
            )
            if not grp:
                raise _bad("Grup parameter tidak ditemukan.")
            data["parameter_group_id"] = grp["gid"]
        if action == "create":
            return canon
        row = await fetch_one(
            "SELECT salaryitemparameterid AS pid, parametername AS pname FROM personalia.salaryitemparameter "
            "WHERE salaryitemparameterid = $1 FOR UPDATE",
            canon["target_id"], conn=conn,
        )
        if not row:
            raise PayrollValidationError(404, "NOT_FOUND", "Komponen gaji tidak ditemukan.")
        if action == "delete" and await fetch_one(
            "SELECT 1 AS x FROM personalia.salaryitemscheme WHERE upper(salaryitemschemename) = $1 LIMIT 1",
            (row["pname"] or "").upper(), conn=conn,
        ):
            raise _conflict("IN_USE", "Komponen masih dipakai pada rencana gaji; nonaktifkan saja.")
        return canon
    if kind == "scheme":
        if action == "create":
            pos = await fetch_one(
                "SELECT positionid AS pid FROM personalia.position WHERE upper(positionid) = $1 AND status = 'A'",
                data["position_id"], conn=conn,
            )
            if not pos:
                raise _bad("Jabatan tidak ditemukan atau tidak aktif.")
            data["position_id"] = pos["pid"]
            return canon
        row = await fetch_one(
            "SELECT salaryschemeid AS sid, positionid AS position_id FROM personalia.salaryscheme "
            "WHERE salaryschemeid = $1 FOR UPDATE",
            canon["target_id"], conn=conn,
        )
        if not row:
            raise PayrollValidationError(404, "NOT_FOUND", "Rencana gaji tidak ditemukan.")
        if action == "delete" and await fetch_one(
            "SELECT 1 AS x FROM personalia.salaryhistory WHERE salaryschemeid = $1 LIMIT 1",
            canon["target_id"], conn=conn,
        ):
            raise _conflict("IN_USE", "Rencana gaji sudah dipakai pada slip gaji; nonaktifkan saja.")
        if action == "edit":
            if (data["position_id"] or "").upper() != (row["position_id"] or "").upper():
                raise _bad("Jabatan pada rencana gaji tidak dapat diubah.")
            data["position_id"] = row["position_id"]
            owned = {int(r["item_id"]) for r in await fetch_all(
                "SELECT salaryitemschemeid AS item_id FROM personalia.salaryitemscheme WHERE salaryschemeid = $1",
                canon["target_id"], conn=conn)}
            for it in data["items"]:
                if it["item_id"] is not None and it["item_id"] not in owned:
                    raise _bad("Item tidak ditemukan pada rencana gaji ini.")
        return canon
    # variable
    if action == "create":
        if await fetch_one(
            "SELECT 1 AS x FROM personalia.parameterglobal WHERE upper(kode_parameter) = $1",
            data["code"].upper(), conn=conn,
        ):
            raise _conflict("DUPLICATE", "Kode variabel sudah digunakan.")
        return canon
    row = await fetch_one(
        "SELECT kode_parameter AS code FROM personalia.parameterglobal "
        "WHERE kode_parameter = $1 AND tipe_parameter = 'G' FOR UPDATE",
        canon["target_id"], conn=conn,
    )
    if not row:
        raise PayrollValidationError(404, "NOT_FOUND", "Variabel penggajian tidak ditemukan.")
    return canon


@asynccontextmanager
async def param_submit_guard(
    payload: dict, branch_code: str, exclude_submission_id: int | None = None,
) -> AsyncIterator[None]:
    """Validasi server + hold guard; mengganti isi `payload` dengan payload kanonik sebelum dipersist."""
    del branch_code  # master penggajian bersifat global (bukan per cabang)
    try:
        canon = canonicalize_param(payload)
    except Exception as e:  # noqa: BLE001
        raise _as_guard(e) from None
    async with transaction() as conn:
        await execute("SELECT pg_advisory_xact_lock(hashtext($1))", param_lock_key(canon), conn=conn)
        if await _pending_param(conn, canon, exclude_submission_id):
            raise PayrollGuardError(
                409, "PENDING_SUBMISSION",
                "Objek ini masih memiliki perubahan yang menunggu otorisasi. Selesaikan (otorisasi/tolak) terlebih dahulu.",
            )
        try:
            canon = await _validate_param_db(conn, canon)
        except Exception as e:  # noqa: BLE001
            raise _as_guard(e) from None
        payload.clear()
        payload.update(canon)
        yield


# ── ID generator (nextval + sinkron MAX(pk) di bawah advisory lock) ───────────

async def _next_ids(conn: Any, alias: str, count: int = 1) -> list[int]:
    table, pk, seq = _ID_SOURCES[alias]
    await conn.execute("SELECT pg_advisory_xact_lock($1)", _ID_LOCK_BASE + _ID_ALIASES.index(alias))
    current = int(await conn.fetchval(f"SELECT COALESCE(MAX({pk}), 0) FROM {table}"))  # noqa: S608 (konstan)
    ids: list[int] = []
    for _ in range(count):
        val = int(await conn.fetchval("SELECT nextval($1)", seq))
        if val <= current:
            val = current + 1
            await conn.execute("SELECT setval($1, $2, true)", seq, val)
        current = val
        ids.append(val)
    return ids


# ── Parameter: dispatcher ─────────────────────────────────────────────────────

async def dispatch_param(payload: dict, user_id: str, branch_code: str) -> int | None:
    """Hitung ulang & tulis parameter dalam SATU transaksi. Return ID entitas numerik (item/skema) atau None."""
    del user_id, branch_code  # maker tercatat di otorisasi.submission
    canon = canonicalize_param(dict(payload or {}))
    async with transaction() as conn:
        await execute("SELECT pg_advisory_xact_lock(hashtext($1))", param_lock_key(canon), conn=conn)
        try:
            canon = await _validate_param_db(conn, canon)
        except HrError as e:
            raise _as_validation(e) from None
        return await _WRITERS[canon["kind"]](conn, canon)


async def _write_group(conn: Any, c: dict) -> None:
    d, a = c["data"], c["action"]
    if a == "create":
        await execute(
            "INSERT INTO personalia.salaryitemparametergroup (parametergroupid, description) VALUES ($1, $2)",
            d["parameter_group_id"], d["description"], conn=conn)
    elif a == "edit":
        await execute(
            "UPDATE personalia.salaryitemparametergroup SET description = $2 WHERE parametergroupid = $1",
            c["target_id"], d["description"], conn=conn)
    else:
        await execute(
            "DELETE FROM personalia.salaryitemparametergroup WHERE parametergroupid = $1", c["target_id"], conn=conn)
    return None


async def _write_item(conn: Any, c: dict) -> int:
    d, a = c["data"], c["action"]
    if a == "create":
        (pid,) = await _next_ids(conn, "salaryitemparameter")
        await execute(
            "INSERT INTO personalia.salaryitemparameter (salaryitemparameterid, parametername, isactive, "
            "description, itemvaluedefault, formuladefault, salaryitemperiod, salaryitemtypedefault, parametergroupid) "
            "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)",
            pid, d["parameter_name"], d["is_active"], d["description"], d["default_value"],
            d["default_formula"], d["period"], d["item_type"], d["parameter_group_id"], conn=conn)
        return pid
    pid = int(c["target_id"])
    if a == "edit":
        await execute(
            "UPDATE personalia.salaryitemparameter SET parametername = $2, isactive = $3, description = $4, "
            "itemvaluedefault = $5, formuladefault = $6, salaryitemperiod = $7, salaryitemtypedefault = $8, "
            "parametergroupid = $9 WHERE salaryitemparameterid = $1",
            pid, d["parameter_name"], d["is_active"], d["description"], d["default_value"],
            d["default_formula"], d["period"], d["item_type"], d["parameter_group_id"], conn=conn)
    elif a == "set_status":
        await execute(
            "UPDATE personalia.salaryitemparameter SET isactive = $2 WHERE salaryitemparameterid = $1",
            pid, d["is_active"], conn=conn)
    else:
        await execute("DELETE FROM personalia.salaryitemparameter WHERE salaryitemparameterid = $1", pid, conn=conn)
    return pid


_INSERT_SCHEME_ITEM = (
    "INSERT INTO personalia.salaryitemscheme (salaryitemschemeid, salaryitemschemename, description, isactive, "
    "itemvalue, formula, salaryitemtype, salaryschemeid) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)"
)


async def _write_scheme(conn: Any, c: dict) -> int:
    d, a = c["data"], c["action"]
    if a == "create":
        (sid,) = await _next_ids(conn, "salaryscheme")
        await execute(
            "INSERT INTO personalia.salaryscheme (salaryschemeid, salaryschemename, isactive, positionid) "
            "VALUES ($1, $2, $3, $4)", sid, d["scheme_name"], d["is_active"], d["position_id"], conn=conn)
        new_ids = await _next_ids(conn, "salaryitemscheme", len(d["items"]))
        for iid, it in zip(new_ids, d["items"]):
            await execute(_INSERT_SCHEME_ITEM, iid, it["item_name"], it["description"], it["is_active"],
                          it["item_value"], it["formula"], it["item_type"], sid, conn=conn)
        return sid
    sid = int(c["target_id"])
    if a == "set_status":
        await execute("UPDATE personalia.salaryscheme SET isactive = $2 WHERE salaryschemeid = $1",
                      sid, d["is_active"], conn=conn)
    elif a == "delete":
        await execute("DELETE FROM personalia.salaryitemscheme WHERE salaryschemeid = $1", sid, conn=conn)
        await execute("DELETE FROM personalia.salaryscheme WHERE salaryschemeid = $1", sid, conn=conn)
    else:  # edit
        await execute("UPDATE personalia.salaryscheme SET salaryschemename = $2, isactive = $3 "
                      "WHERE salaryschemeid = $1", sid, d["scheme_name"], d["is_active"], conn=conn)
        kept = {it["item_id"] for it in d["items"] if it["item_id"] is not None}
        existing = await fetch_all(
            "SELECT salaryitemschemeid AS item_id FROM personalia.salaryitemscheme WHERE salaryschemeid = $1",
            sid, conn=conn)
        for row in existing:
            if int(row["item_id"]) in kept:
                continue
            used = await fetch_one(  # riwayat slip merujuk item → jangan hapus (INNER JOIN: abaikan orphan legacy)
                "SELECT 1 AS x FROM personalia.salaryitemhistory ih "
                "JOIN personalia.salaryhistory sh ON sh.salaryhistoryid = ih.salaryhistoryid "
                "WHERE ih.salaryitemschemeid = $1 LIMIT 1", int(row["item_id"]), conn=conn)
            if used:
                await execute("UPDATE personalia.salaryitemscheme SET isactive = 'F' WHERE salaryitemschemeid = $1",
                              int(row["item_id"]), conn=conn)
            else:
                await execute("DELETE FROM personalia.salaryitemscheme WHERE salaryitemschemeid = $1",
                              int(row["item_id"]), conn=conn)
        fresh = [it for it in d["items"] if it["item_id"] is None]
        new_ids = await _next_ids(conn, "salaryitemscheme", len(fresh)) if fresh else []
        for iid, it in zip(new_ids, fresh):
            await execute(_INSERT_SCHEME_ITEM, iid, it["item_name"], it["description"], it["is_active"],
                          it["item_value"], it["formula"], it["item_type"], sid, conn=conn)
        for it in d["items"]:
            if it["item_id"] is not None:
                await execute(
                    "UPDATE personalia.salaryitemscheme SET salaryitemschemename = $2, description = $3, "
                    "isactive = $4, itemvalue = $5, formula = $6, salaryitemtype = $7 "
                    "WHERE salaryitemschemeid = $1 AND salaryschemeid = $8",
                    it["item_id"], it["item_name"], it["description"], it["is_active"], it["item_value"],
                    it["formula"], it["item_type"], sid, conn=conn)
    return sid


async def _write_variable(conn: Any, c: dict) -> None:
    d, a = c["data"], c["action"]
    if a == "create":  # server memaksa tipe_parameter='G'
        await execute(
            "INSERT INTO personalia.parameterglobal (kode_parameter, tipe_parameter, nilai_parameter, deskripsi) "
            "VALUES ($1, 'G', $2, $3)", d["code"], d["value"], d["description"], conn=conn)
    elif a == "edit":
        await execute(
            "UPDATE personalia.parameterglobal SET nilai_parameter = $2, deskripsi = $3 "
            "WHERE kode_parameter = $1 AND tipe_parameter = 'G'", c["target_id"], d["value"], d["description"],
            conn=conn)
    else:
        await execute("DELETE FROM personalia.parameterglobal WHERE kode_parameter = $1 AND tipe_parameter = 'G'",
                      c["target_id"], conn=conn)
    return None


_WRITERS = {"group": _write_group, "item": _write_item, "scheme": _write_scheme, "variable": _write_variable}


# ══ Slip gaji ═════════════════════════════════════════════════════════════════

def parse_slip_input(payload: dict) -> dict:
    """Struktur payload slip (murni). Kolom klien/meta (nama, arah, total, is_valid, ...) DIBUANG."""
    if not isinstance(payload, dict):
        raise _bad("Payload tidak valid.")
    if payload.get("action", "create") != "create":
        raise _bad("Slip gaji yang sudah tercatat terkunci dan tidak dapat diubah.")
    emp = payload.get("employee_id")
    if not isinstance(emp, str) or not emp.strip() or len(emp.strip()) > 20 or not _ID_RE.fullmatch(emp.strip()):
        raise _bad("employee_id tidak valid.")
    month = _int(payload.get("month_period"), "month_period", lo=1, hi=12)
    year = _int(payload.get("year_period"), "year_period", lo=MIN_YEAR, hi=date.today().year + 1)
    items_in = payload.get("items")
    if items_in is None:
        items_in = []
    if not isinstance(items_in, list) or len(items_in) > 100:
        raise _bad("items tidak valid.")
    items: list[dict] = []
    seen: set[int] = set()
    for idx, it in enumerate(items_in, start=1):
        if not isinstance(it, dict):
            raise _bad(f"Item #{idx} tidak valid.")
        name = it.get("item_name")
        sid = it.get("salary_item_scheme_id")
        if (isinstance(name, str) and name.strip().upper() in _DUMMY_ITEM_NAMES) or sid in (None, "", 0, "0"):
            continue  # baris dummy ringkasan dibuang
        sid = _int(sid, f"Item #{idx}: salary_item_scheme_id")
        if sid in seen:
            raise _bad("Item slip ganda.")
        seen.add(sid)
        items.append({
            "salary_item_scheme_id": sid,
            "item_value": _num(it.get("item_value"), f"Item #{idx}: nilai", allow_none=True),
            "is_active": _enum(it, "is_active", f"Item #{idx}: is_active", ACTIVE_FLAGS, default="T"),
        })
    return {
        "employee_id": emp.strip().upper(),
        "salary_scheme_id": _int(payload.get("salary_scheme_id"), "salary_scheme_id"),
        "month_period": month,
        "year_period": year,
        "description": _text(payload, "description", "Keterangan", 200),
        "items": items,
    }


def slip_lock_key(employee_id: str, month: int, year: int) -> str:
    return f"hr_salary_slip:{employee_id.strip().upper()}:{year}-{month:02d}"


async def _pending_slip(conn: Any, inp: dict, exclude_id: int | None) -> dict | None:
    sql = (
        "SELECT s.id FROM otorisasi.submission s WHERE s.entity_type = $1 "
        "AND s.status = ANY(CAST($2 AS TEXT[])) AND upper(s.payload->>'employee_id') = $3 "
        "AND s.payload->>'month_period' = $4 AND s.payload->>'year_period' = $5"
    )
    params: list[Any] = [
        ENTITY_SLIP, list(HOLD_STATUSES), inp["employee_id"], str(inp["month_period"]), str(inp["year_period"]),
    ]
    if exclude_id is not None:
        params.append(int(exclude_id))
        sql += f" AND s.id <> ${len(params)}"
    return await fetch_one(sql + " LIMIT 1", *params, conn=conn)


async def _resolve_slip(
    conn: Any, inp: dict, branch_code: str, *, fill_missing: bool, expected_totals: dict | None = None,
) -> tuple[dict, dict]:
    """Validasi DB + hitung ulang. Return `(payload_kanonik, emp)`.

    `fill_missing=True` (guard): item skema aktif dihitung server (formula), item klien hanya meng-override
    nilai/centang. `False` (dispatcher): item = isi payload (yang sudah dilihat approver), divalidasi ulang
    ke skema, total dihitung ulang & harus sama dengan total payload.
    """
    branch = (branch_code or "").strip().upper()
    if not branch or len(branch) > 5:
        raise _bad("branch_code tidak valid.")
    try:
        emp = await payroll.require_payroll_employee(conn, inp["employee_id"], branch, for_update=True)
        await payroll.require_scheme_for(conn, inp["salary_scheme_id"], emp)
    except HrError as e:
        raise _as_validation(e) from None
    if await fetch_one(
        "SELECT 1 AS x FROM personalia.salaryhistory WHERE employeeid = $1 AND monthperiod = $2 "
        "AND yearperiod = $3 LIMIT 1",
        emp["employee_id"], inp["month_period"], str(inp["year_period"]), conn=conn,
    ):
        raise _conflict("DUPLICATE", "Slip gaji untuk karyawan dan periode ini sudah ada.")
    if fill_missing:
        try:
            computed, _vars = await payroll.compute_scheme_items(
                conn, emp, inp["salary_scheme_id"], inp["month_period"], inp["year_period"])
        except fx.FormulaError as e:
            raise _bad(safe_error(e)) from None
        by_id = {c["salary_item_scheme_id"]: c for c in computed}
        for it in inp["items"]:
            base = by_id.get(it["salary_item_scheme_id"])
            if base is None:
                raise _bad("Item tidak termasuk dalam rencana gaji yang aktif.")
            if it["item_value"] is not None:
                base["item_value"] = it["item_value"]
            base["is_active"] = it["is_active"]
        items = computed
    else:
        scheme_items = {
            int(r["item_id"]): r for r in await repo.scheme_items_all(conn, inp["salary_scheme_id"])}
        items = []
        for it in inp["items"]:
            row = scheme_items.get(it["salary_item_scheme_id"])
            if row is None:
                raise _conflict("STALE_PAYLOAD", "Item slip tidak lagi termasuk dalam rencana gaji.")
            if it["item_value"] is None:
                raise _bad("Nilai item slip tidak lengkap.")
            items.append({
                "salary_item_scheme_id": it["salary_item_scheme_id"], "item_name": row["item_name"],
                "direction": row["direction"], "item_value": it["item_value"], "is_active": it["is_active"],
            })
    if not any(i["is_active"] == "T" for i in items):
        raise _bad("Slip gaji harus memiliki minimal satu item aktif.")
    _inc, _ded, totals = payroll.split_items(items)
    if totals["net_salary"] < 0:
        raise _bad("Gaji bersih tidak boleh negatif (potongan melebihi pendapatan).")
    if expected_totals is not None:
        for key in ("gross_total", "deduction_total", "net_salary"):
            if payroll.money(expected_totals.get(key)) != payroll.money(totals[key]):
                raise _conflict("STALE_PAYLOAD", "Payload slip tidak konsisten; ajukan ulang.")
    canon = {
        "action": "create", "employee_id": emp["employee_id"], "salary_scheme_id": inp["salary_scheme_id"],
        "month_period": inp["month_period"], "year_period": inp["year_period"],
        "description": inp["description"], "items": items, "totals": totals,
    }
    return canon, emp


@asynccontextmanager
async def slip_submit_guard(
    payload: dict, branch_code: str, exclude_submission_id: int | None = None,
) -> AsyncIterator[None]:
    """Validasi server + hold + hitung ulang; mengganti `payload` dengan payload kanonik (item & total server)."""
    try:
        inp = parse_slip_input(payload)
    except Exception as e:  # noqa: BLE001
        raise _as_guard(e) from None
    async with transaction() as conn:
        await execute(
            "SELECT pg_advisory_xact_lock(hashtext($1))",
            slip_lock_key(inp["employee_id"], inp["month_period"], inp["year_period"]), conn=conn)
        if await _pending_slip(conn, inp, exclude_submission_id):
            raise PayrollGuardError(
                409, "PENDING_SUBMISSION",
                "Slip gaji karyawan & periode ini masih menunggu otorisasi. Selesaikan (otorisasi/tolak) terlebih dahulu.",
            )
        try:
            canon, _emp = await _resolve_slip(conn, inp, branch_code, fill_missing=True)
        except Exception as e:  # noqa: BLE001
            raise _as_guard(e) from None
        payload.clear()
        payload.update(canon)
        yield


async def _approval_meta(conn: Any, canon: dict) -> tuple[int | None, str | None]:
    """Submission yang sedang PROCESSING untuk slip ini + approver terakhir (hold guard menjamin unik)."""
    sub = await fetch_one(
        "SELECT s.id FROM otorisasi.submission s WHERE s.entity_type = $1 AND s.status = 'PROCESSING' "
        "AND upper(s.payload->>'employee_id') = $2 AND s.payload->>'month_period' = $3 "
        "AND s.payload->>'year_period' = $4 ORDER BY s.id DESC LIMIT 1",
        ENTITY_SLIP, canon["employee_id"].upper(), str(canon["month_period"]), str(canon["year_period"]), conn=conn)
    if not sub:
        return None, None
    appr = await fetch_one(
        "SELECT a.authorizer_id AS approver FROM otorisasi.approval_log a "
        "WHERE a.submission_id = $1 AND a.status = 'APPROVED' ORDER BY a.logged_at DESC, a.id DESC LIMIT 1",
        int(sub["id"]), conn=conn)
    return int(sub["id"]), (appr["approver"] if appr else None)


async def dispatch_slip(payload: dict, user_id: str, branch_code: str) -> int:
    """Hitung ulang & tulis slip dalam SATU transaksi. Return `salaryhistoryid`."""
    inp = parse_slip_input(dict(payload or {}))
    async with transaction() as conn:
        await execute(
            "SELECT pg_advisory_xact_lock(hashtext($1))",
            slip_lock_key(inp["employee_id"], inp["month_period"], inp["year_period"]), conn=conn)
        canon, emp = await _resolve_slip(
            conn, inp, branch_code, fill_missing=False, expected_totals=(payload or {}).get("totals"))
        submission_id, approver = await _approval_meta(conn, canon)
        (hist_id,) = await _next_ids(conn, "salaryhistory")
        await execute(
            "INSERT INTO personalia.salaryhistory (salaryhistoryid, salaryreceiveddate, workunit, position, "
            "description, salaryvalue, employeeid, salaryschemeid, monthperiod, yearperiod, created_by, "
            "approved_by, submission_id) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)",
            hist_id, datetime.now(), emp["work_unit_id"], emp["position_id"], canon["description"],
            canon["totals"]["net_salary"], emp["employee_id"], canon["salary_scheme_id"], canon["month_period"],
            str(canon["year_period"]), user_id, approver, submission_id, conn=conn)
        active = [i for i in canon["items"] if i["is_active"] == "T"]  # parity legacy: hanya item aktif disimpan
        for item_id, it in zip(await _next_ids(conn, "salaryitemhistory", len(active)), active):
            await execute(
                "INSERT INTO personalia.salaryitemhistory (salaryitemid, salaryitemvalue, salaryhistoryid, "
                "salaryitemschemeid, description) VALUES ($1, $2, $3, $4, $5)",
                item_id, it["item_value"], hist_id, it["salary_item_scheme_id"], it["direction"], conn=conn)
        latest = await fetch_one(
            "SELECT salaryhistoryid AS hid FROM personalia.salaryhistory WHERE employeeid = $1 "
            "ORDER BY CAST(yearperiod AS INTEGER) DESC, monthperiod DESC, salaryhistoryid DESC LIMIT 1",
            emp["employee_id"], conn=conn)
        if latest and int(latest["hid"]) == hist_id:  # hanya bila periode ini yang terbaru
            await execute(
                "UPDATE personalia.employee SET salaryhistoryid = $1 WHERE employeeid = $2",
                hist_id, emp["employee_id"], conn=conn)
        return hist_id
