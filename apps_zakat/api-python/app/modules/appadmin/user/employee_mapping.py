"""Pemetaan login ↔ karyawan (K7/O1): field opsional `employee_id` di Manajemen User.

Sumber kebenaran = `personalia.logincorporate (login, employeeid)` (business DB).
Lintas DB (auth + business) TIDAK atomik, jadi urutan tulis dibuat eksplisit:

  1. BACA/VALIDASI (tanpa menulis): user aktif di `isf_auth.users` (auth DB) dan
     `enterprise.userapp`; karyawan ada & `isactive='T'`; 1 karyawan ↔ 1 login.
  2. TULIS business DB (satu transaksi + advisory lock): upsert/delete `logincorporate`.
  3. TULIS auth DB: `isf_auth.audit_log` (WAJIB — fail-closed).
     Bila langkah 3 gagal → KOMPENSASI: kembalikan `logincorporate` ke kondisi semula
     (transaksi baru). Bila kompensasi juga gagal → `MAPPING_SYNC_FAILED` (500) dan
     di-log keras agar dicek manual; jangan pernah menelan error ini.

Identitas pelaku (`actor`) wajib (`require_actor`) — dikirim BFF dari session.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from app.modules.hr.errors import HrError, conflict, invalid, not_found
from app.shared.actor import require_actor
from app.shared.audit import write_audit
from app.shared.db import execute, fetch_all, fetch_one, get_isf_auth_pool, transaction

logger = logging.getLogger(__name__)

LOCK_LOGIN_MAPPING = 8_004_006
_EMPLOYEE_RE = re.compile(r"^[A-Za-z0-9_-]{1,20}$")


async def _auth_user_active(username: str) -> bool | None:
    """True/False = status user di auth DB; None = user tidak ada."""
    async with get_isf_auth_pool().acquire() as conn:
        status = await conn.fetchval("SELECT status FROM isf_auth.users WHERE username = $1", username)
    if status is None:
        return None
    return status == "active"


async def get_user_employee(user_id: str) -> dict:
    login = user_id.strip().upper()
    user = await fetch_one("SELECT id_user FROM enterprise.userapp WHERE id_user = $1", login)
    if not user:
        raise not_found("User tidak ditemukan.")
    row = await fetch_one(
        "SELECT lc.employeeid AS employee_id, COALESCE(i.individuname, '') AS employee_name, "
        "COALESCE(e.isactive = 'T', FALSE) AS is_employee_active "
        "FROM personalia.logincorporate lc "
        "LEFT JOIN personalia.employee e ON e.employeeid = lc.employeeid "
        "LEFT JOIN personalia.individu i ON i.individuid = e.individuid "
        "WHERE upper(lc.login) = $1",
        login,
    )
    if not row:
        return {"user_id": login, "employee_id": None, "employee_name": None, "is_employee_active": None}
    return {"user_id": login, **row}


async def lookup_employees(search: str | None = None, limit: int = 50) -> list[dict]:
    """Karyawan aktif untuk dropdown — field minimal (tanpa PII sensitif)."""
    params: list[Any] = []
    where = "WHERE e.isactive = 'T'"
    if search and search.strip():
        params.append(f"%{search.strip()}%")
        where += f" AND (e.employeeid ILIKE $1 OR i.individuname ILIKE $1)"
    params.append(min(max(limit, 1), 200))
    return await fetch_all(
        "SELECT e.employeeid AS employee_id, COALESCE(i.individuname, '') AS employee_name, "
        "w.description AS work_unit_name, p.description AS position_name, "
        "(SELECT lc.login FROM personalia.logincorporate lc WHERE lc.employeeid = e.employeeid LIMIT 1) AS mapped_login "
        "FROM personalia.employee e "
        "LEFT JOIN personalia.individu i ON i.individuid = e.individuid "
        "LEFT JOIN personalia.workunit w ON w.workunitid = e.workunitid "
        "LEFT JOIN personalia.position p ON p.positionid = e.positionid "
        f"{where} ORDER BY i.individuname, e.employeeid LIMIT ${len(params)}",
        *params,
    )


async def _restore(login: str, previous: str | None, current: str | None) -> None:
    """Kompensasi: kembalikan `logincorporate` untuk `login` ke `previous`."""
    async with transaction() as conn:
        await execute("SELECT pg_advisory_xact_lock($1)", LOCK_LOGIN_MAPPING, conn=conn)
        if previous is None:
            await execute("DELETE FROM personalia.logincorporate WHERE upper(login) = $1", login, conn=conn)
        elif current is None:
            await execute(
                "INSERT INTO personalia.logincorporate (login, employeeid) VALUES ($1, $2)",
                login,
                previous,
                conn=conn,
            )
        else:
            await execute(
                "UPDATE personalia.logincorporate SET employeeid = $1 WHERE upper(login) = $2",
                previous,
                login,
                conn=conn,
            )


async def set_user_employee(user_id: str, employee_id: str | None, actor: str | None) -> dict:
    """Set (employee_id terisi) atau hapus (None) pemetaan login ↔ karyawan."""
    actor_id = require_actor(actor, "updated_by")
    login = user_id.strip().upper()
    emp: str | None = None
    if employee_id is not None and employee_id.strip():
        emp = employee_id.strip()
        if not _EMPLOYEE_RE.fullmatch(emp):
            raise invalid("ID karyawan tidak valid.")

    # 1. Validasi (baca) — user aktif di business + auth DB.
    biz_user = await fetch_one("SELECT status_profil FROM enterprise.userapp WHERE id_user = $1", login)
    if not biz_user:
        raise not_found("User tidak ditemukan.")
    auth_active = await _auth_user_active(login)
    if emp is not None and (biz_user["status_profil"] != "A" or auth_active is not True):
        raise conflict("USER_INACTIVE", "User harus aktif untuk dipetakan ke karyawan.")

    # 2. Tulis business DB (transaksi + lock).
    async with transaction() as conn:
        await execute("SELECT pg_advisory_xact_lock($1)", LOCK_LOGIN_MAPPING, conn=conn)
        cur = await fetch_one(
            "SELECT employeeid FROM personalia.logincorporate WHERE upper(login) = $1 FOR UPDATE",
            login,
            conn=conn,
        )
        previous = cur["employeeid"] if cur else None
        if emp is None:
            if cur is None:
                return {"user_id": login, "employee_id": None, "changed": False}
            await execute("DELETE FROM personalia.logincorporate WHERE upper(login) = $1", login, conn=conn)
        else:
            employee = await fetch_one(
                "SELECT isactive FROM personalia.employee WHERE employeeid = $1", emp, conn=conn
            )
            if not employee:
                raise not_found("Karyawan tidak ditemukan.")
            if employee["isactive"] != "T":
                raise conflict("EMPLOYEE_INACTIVE", "Karyawan nonaktif tidak dapat dipetakan ke login.")
            other = await fetch_one(
                "SELECT login FROM personalia.logincorporate WHERE employeeid = $1 AND upper(login) <> $2",
                emp,
                login,
                conn=conn,
            )
            if other:
                raise conflict("EMPLOYEE_ALREADY_MAPPED", "Karyawan sudah dipetakan ke login lain.")
            if cur is None:
                await execute(
                    "INSERT INTO personalia.logincorporate (login, employeeid) VALUES ($1, $2)",
                    login,
                    emp,
                    conn=conn,
                )
            else:
                await execute(
                    "UPDATE personalia.logincorporate SET employeeid = $1 WHERE upper(login) = $2",
                    emp,
                    login,
                    conn=conn,
                )

    # 3. Tulis auth DB (audit wajib) — gagal → kompensasi langkah 2.
    event = "hr_login_mapping_removed" if emp is None else "hr_login_mapping_set"
    try:
        await write_audit(
            event,
            user_id=actor_id,
            payload={"target_user_id": login, "employee_id": emp, "previous_employee_id": previous},
        )
    except Exception as audit_exc:
        logger.error("audit pemetaan login gagal (%s) — kompensasi dijalankan", type(audit_exc).__name__)
        try:
            await _restore(login, previous, emp)
        except Exception as restore_exc:
            logger.critical(
                "KOMPENSASI pemetaan login GAGAL login=%s previous=%s current=%s (%s) — cek manual personalia.logincorporate",
                login,
                previous,
                emp,
                type(restore_exc).__name__,
            )
            raise HrError(
                500,
                "MAPPING_SYNC_FAILED",
                "Pemetaan tersimpan tetapi audit gagal dan pembatalan otomatis juga gagal; hubungi administrator.",
            ) from None
        raise HrError(
            503, "AUDIT_UNAVAILABLE", "Audit tidak tersedia; perubahan pemetaan dibatalkan. Coba lagi."
        ) from None
    return {"user_id": login, "employee_id": emp, "changed": True}
