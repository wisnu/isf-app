"""Query DB modul Notifikasi (schema `fund`). SQL parametrik; tabel legacy dipakai apa adanya (TANPA ALTER)."""

from __future__ import annotations

import datetime
from typing import Any

from app.shared.db import fetch_all, fetch_one
from app.shared.scope import add_branch_filter

_TS = "YYYY-MM-DD HH24:MI:SS"

# Kolom `password` SENGAJA tidak pernah di-SELECT (lihat get_active_sender).
_SENDER_SQL = """
    SELECT emailaddress AS email_address
    FROM fund.senderemail
    WHERE isactive = 'T'
    ORDER BY idsenderemail DESC
    LIMIT 1
"""


async def get_active_template(jenisbody: str, *, conn: Any = None, for_update: bool = False) -> dict | None:
    sql = f"""
        SELECT emailbodyid AS id, jenisbody, subject, body,
               userinput AS updated_by,
               to_char(tanggalinput, '{_TS}') AS updated_at
        FROM fund.emailbody
        WHERE jenisbody = $1 AND isactive = 'T'
        ORDER BY emailbodyid DESC
        LIMIT 1
    """
    if for_update:
        sql += " FOR UPDATE"
    return await fetch_one(sql, jenisbody, conn=conn)


async def deactivate_templates(jenisbody: str, actor: str, *, conn: Any) -> None:
    await conn.execute(
        """
        UPDATE fund.emailbody
        SET isactive = 'F', tanggalubah = LOCALTIMESTAMP, userubah = $2
        WHERE jenisbody = $1 AND isactive = 'T'
        """,
        jenisbody, actor,
    )


async def next_template_id(conn: Any) -> int:
    """ID berikutnya `fund.emailbody` via `fund.id_gen` (kolom PK tanpa default). Pemanggil WAJIB memegang advisory lock."""
    row = await conn.fetchrow("SELECT last_id FROM fund.id_gen WHERE id_code = $1 FOR UPDATE", "EmailBody")
    if row:
        new_id = row["last_id"] + 1
        await conn.execute("UPDATE fund.id_gen SET last_id = $1 WHERE id_code = $2", new_id, "EmailBody")
        return new_id
    new_id = await conn.fetchval("SELECT COALESCE(MAX(emailbodyid), 0) + 1 FROM fund.emailbody")
    await conn.execute(
        "INSERT INTO fund.id_gen(id_code, last_id, locked) VALUES($1, $2, $3)", "EmailBody", new_id, "F"
    )
    return new_id


async def insert_template(
    conn: Any, *, template_id: int, jenisbody: str, subject: str | None, body: str, actor: str
) -> None:
    await conn.execute(
        """
        INSERT INTO fund.emailbody
            (emailbodyid, jenisbody, subject, body, isactive, userinput, tanggalinput)
        VALUES ($1, $2, $3, $4, 'T', $5, LOCALTIMESTAMP)
        """,
        template_id, jenisbody, subject, body, actor,
    )


async def get_active_sender() -> dict | None:
    return await fetch_one(_SENDER_SQL)


def _log_query(deleted: bool) -> tuple[str, str]:
    """(SELECT kolom, FROM+JOIN) untuk smslog / smslogdeleted. Cabang diambil dari donor (smslog tak punya kolom cabang)."""
    if deleted:
        cols = f"""
            l.log_id, l.donorid AS donor_id, d.donorname AS donor_name, l.phonenumber AS phone_number,
            l.messagetype AS message_type, e.enum_description AS message_type_label, l.message,
            to_char(l.log_date, 'YYYY-MM-DD') AS log_date, to_char(l.log_time, 'HH24:MI:SS') AS log_time,
            l.userid AS user_id,
            CAST(NULL AS varchar) AS status, CAST(NULL AS varchar) AS message_id,
            to_char(l.deleted_datetime, '{_TS}') AS deleted_at, l.deleted_userid AS deleted_by
        """
        frm = "fund.smslogdeleted l"
    else:
        cols = """
            l.log_id, l.donorid AS donor_id, d.donorname AS donor_name, l.phonenumber AS phone_number,
            l.messagetype AS message_type, e.enum_description AS message_type_label, l.message,
            to_char(l.log_date, 'YYYY-MM-DD') AS log_date, to_char(l.log_time, 'HH24:MI:SS') AS log_time,
            l.userid AS user_id,
            l.extmsgstatusdesc AS status, l.extmessageid AS message_id,
            CAST(NULL AS varchar) AS deleted_at, CAST(NULL AS varchar) AS deleted_by
        """
        frm = "fund.smslog l"
    join = f"""
        {frm}
        LEFT JOIN fund.donor d ON d.donorid = l.donorid
        LEFT JOIN fund.enum_int e ON e.enum_name = 'eSMSContent' AND e.enum_value = l.messagetype
    """
    return cols, join


async def list_sms_logs(
    *,
    deleted: bool,
    date_from: datetime.date,
    date_to: datetime.date,
    message_type: int | None,
    limit: int,
    page: int,
    scope_branch: str | None,
) -> tuple[list[dict], int]:
    cols, join = _log_query(deleted)
    where = "WHERE l.log_date >= CAST($1 AS date) AND l.log_date < CAST($2 AS date) + 1"
    params: list[Any] = [date_from, date_to]
    if message_type is not None:
        params.append(message_type)
        where += f" AND l.messagetype = ${len(params)}"
    # Single-branch: hanya log donor cabangnya (log tanpa donor ikut tersaring keluar).
    where, params = add_branch_filter(f"{where}", params, "d.branchcode", scope_branch)

    total_row = await fetch_one(f"SELECT COUNT(*) AS n FROM {join} {where}", *params)
    total = int(total_row["n"]) if total_row else 0

    offset = (page - 1) * limit
    rows = await fetch_all(
        f"SELECT {cols} FROM {join} {where} "
        f"ORDER BY l.log_date DESC, l.log_time DESC, l.log_id DESC "
        f"LIMIT {int(limit)} OFFSET {int(offset)}",
        *params,
    )
    return rows, total
