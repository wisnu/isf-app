"""Pengumuman (announcement) — auth DB (`isf_auth.*`) + lookup role dari business DB.

Aturan:
- Semua query memfilter `tenant_id` dan memakai parameter terikat.
- Kondisi "terlihat oleh user" satu sumber (`_VISIBLE_BASE`) dipakai oleh `list_active`
  dan `mark_read`.
- `body` tidak pernah di-log.
"""

from __future__ import annotations

import logging
import math
from datetime import date, datetime, timedelta, timezone

from app.modules.appadmin.announcement.schema import (
    ActiveAnnouncementOut,
    AnnouncementCreate,
    AnnouncementDetail,
    AnnouncementListItem,
    AnnouncementUpdate,
)
from app.shared.db import fetch_all, get_isf_auth_pool

logger = logging.getLogger(__name__)

_WIB = timezone(timedelta(hours=7))
ACTIVE_LIMIT = 20

# Kebijakan rotasi password: nilai bawaan bila `enterprise.parameterglobal` tidak punya /
# berisi nilai tak valid untuk PWD_EXP (masa berlaku, hari) dan WAR_PWD (jendela peringatan, hari).
DEFAULT_PWD_EXP_DAYS = 90
DEFAULT_PWD_WARN_DAYS = 10

LEVEL_ORDER = {"critical": 0, "warning": 1, "info": 2}


def jakarta_today() -> date:
    return datetime.now(_WIB).date()


def derive_state(is_active: bool, start_date: date, end_date: date | None, today: date) -> str:
    """inactive → scheduled → expired → live (end_date inklusif)."""
    if not is_active:
        return "inactive"
    if start_date > today:
        return "scheduled"
    if end_date is not None and end_date < today:
        return "expired"
    return "live"


def priority_key(level: str, start_date: date, ann_id: int) -> tuple:
    """Urutan antrean: critical → warning → info, lalu start_date DESC, id DESC."""
    return (LEVEL_ORDER.get(level, 3), -start_date.toordinal(), -ann_id)


def _norm_roles(roles: list[str] | None) -> list[str]:
    out: list[str] = []
    for r in roles or []:
        rid = (r or "").strip().upper()
        if rid and rid not in out:
            out.append(rid)
    return out


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# Kondisi "terlihat" (tanpa status baca). $1=tenant, $2=today(date), $3=roles(text[]).
_VISIBLE_BASE = (
    "a.tenant_id = $1 AND a.is_active "
    "AND a.start_date <= $2 AND (a.end_date IS NULL OR a.end_date >= $2) "
    "AND (a.target_type = 'all' OR EXISTS ("
    "SELECT 1 FROM isf_auth.announcement_role r "
    "WHERE r.announcement_id = a.id AND r.role_id = ANY(CAST($3 AS text[]))))"
)

_ADMIN_COLUMNS = (
    "a.id, a.title, a.level, a.target_type, a.start_date, a.end_date, a.is_active, "
    "a.created_by, a.created_at, a.updated_at, "
    "COALESCE((SELECT array_agg(CAST(r.role_id AS text) ORDER BY r.role_id) "
    "FROM isf_auth.announcement_role r WHERE r.announcement_id = a.id), "
    "CAST(ARRAY[] AS text[])) AS role_ids, "
    "(SELECT COUNT(*) FROM isf_auth.announcement_read x WHERE x.announcement_id = a.id) AS read_count"
)


def _to_item(row: dict, today: date, *, with_body: bool = False):
    data = {
        "id": row["id"],
        "title": row["title"],
        "level": row["level"],
        "target_type": row["target_type"],
        "role_ids": list(row["role_ids"] or []),
        "start_date": row["start_date"],
        "end_date": row["end_date"],
        "is_active": row["is_active"],
        "state": derive_state(row["is_active"], row["start_date"], row["end_date"], today),
        "read_count": int(row["read_count"]),
        "created_by": row["created_by"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    if with_body:
        return AnnouncementDetail(**data, body=row["body"])
    return AnnouncementListItem(**data)


async def _unknown_roles(role_ids: list[str]) -> list[str]:
    """Role yang tidak ada / tidak aktif di enterprise.peran (business DB)."""
    if not role_ids:
        return []
    rows = await fetch_all(
        "SELECT id_peran FROM enterprise.peran "
        "WHERE status_peran = 'A' AND id_peran = ANY(CAST($1 AS text[]))",
        role_ids,
    )
    known = {r["id_peran"] for r in rows}
    return [r for r in role_ids if r not in known]


async def _validate_roles(payload) -> None:
    if payload.target_type == "roles":
        missing = await _unknown_roles(payload.role_ids)
        if missing:
            raise ValueError(f"Role tidak dikenal atau tidak aktif: {', '.join(missing)}")


async def lookup_roles() -> list[dict]:
    rows = await fetch_all(
        "SELECT id_peran, nama_peran FROM enterprise.peran "
        "WHERE status_peran = 'A' ORDER BY id_peran"
    )
    return [{"role_id": r["id_peran"], "role_name": r["nama_peran"] or r["id_peran"]} for r in rows]


async def list_announcements(
    tenant_id: str,
    page: int = 1,
    limit: int = 25,
    keyword: str | None = None,
    state: str | None = None,
    level: str | None = None,
) -> tuple[list[AnnouncementListItem], int]:
    today = jakarta_today()
    params: list = [tenant_id]
    where = ["a.tenant_id = $1"]

    if keyword and keyword.strip():
        params.append(f"%{_escape_like(keyword.strip())}%")
        where.append(
            f"(a.title ILIKE ${len(params)} ESCAPE '\\' OR a.body ILIKE ${len(params)} ESCAPE '\\')"
        )
    if level:
        params.append(level)
        where.append(f"a.level = ${len(params)}")
    if state:
        params.append(today)
        t = f"${len(params)}"
        if state == "inactive":
            where.append("NOT a.is_active")
        elif state == "scheduled":
            where.append(f"a.is_active AND a.start_date > {t}")
        elif state == "expired":
            where.append(f"a.is_active AND a.end_date IS NOT NULL AND a.end_date < {t}")
        elif state == "live":
            where.append(
                f"a.is_active AND a.start_date <= {t} AND (a.end_date IS NULL OR a.end_date >= {t})"
            )
        else:
            raise ValueError("state tidak valid")

    where_sql = " AND ".join(where)
    async with get_isf_auth_pool().acquire() as conn:
        total = await conn.fetchval(
            f"SELECT COUNT(*) FROM isf_auth.announcement a WHERE {where_sql}", *params
        )
        n = len(params)
        rows = await conn.fetch(
            f"SELECT {_ADMIN_COLUMNS} FROM isf_auth.announcement a WHERE {where_sql} "
            f"ORDER BY a.created_at DESC, a.id DESC LIMIT ${n + 1} OFFSET ${n + 2}",
            *params, limit, (page - 1) * limit,
        )
    return [_to_item(dict(r), today) for r in rows], int(total or 0)


async def get_announcement(tenant_id: str, ann_id: int) -> AnnouncementDetail | None:
    async with get_isf_auth_pool().acquire() as conn:
        row = await conn.fetchrow(
            f"SELECT {_ADMIN_COLUMNS}, a.body FROM isf_auth.announcement a "
            "WHERE a.id = $1 AND a.tenant_id = $2",
            ann_id, tenant_id,
        )
    return _to_item(dict(row), jakarta_today(), with_body=True) if row else None


async def _replace_roles(conn, ann_id: int, role_ids: list[str]) -> None:
    await conn.execute("DELETE FROM isf_auth.announcement_role WHERE announcement_id = $1", ann_id)
    if role_ids:
        await conn.executemany(
            "INSERT INTO isf_auth.announcement_role (announcement_id, role_id) VALUES ($1, $2)",
            [(ann_id, rid) for rid in role_ids],
        )


async def create_announcement(payload: AnnouncementCreate, actor: str) -> AnnouncementDetail:
    await _validate_roles(payload)
    start = payload.start_date or jakarta_today()
    if payload.end_date is not None and payload.end_date < start:
        raise ValueError("Tanggal selesai tidak boleh sebelum tanggal mulai")
    async with get_isf_auth_pool().acquire() as conn:
        async with conn.transaction():
            ann_id = await conn.fetchval(
                "INSERT INTO isf_auth.announcement "
                "(tenant_id, title, body, level, target_type, start_date, end_date, is_active, created_by) "
                "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9) RETURNING id",
                payload.tenant_id, payload.title, payload.body, payload.level,
                payload.target_type, start, payload.end_date, payload.is_active, actor,
            )
            await _replace_roles(conn, ann_id, payload.role_ids if payload.target_type == "roles" else [])
    result = await get_announcement(payload.tenant_id, ann_id)
    assert result is not None
    return result


async def update_announcement(
    ann_id: int, payload: AnnouncementUpdate, actor: str
) -> AnnouncementDetail | None:
    await _validate_roles(payload)
    start = payload.start_date or jakarta_today()
    if payload.end_date is not None and payload.end_date < start:
        raise ValueError("Tanggal selesai tidak boleh sebelum tanggal mulai")
    async with get_isf_auth_pool().acquire() as conn:
        async with conn.transaction():
            updated = await conn.fetchval(
                "UPDATE isf_auth.announcement SET title=$3, body=$4, level=$5, target_type=$6, "
                "start_date=$7, end_date=$8, is_active=$9, updated_by=$10, updated_at=NOW() "
                "WHERE id=$1 AND tenant_id=$2 RETURNING id",
                ann_id, payload.tenant_id, payload.title, payload.body, payload.level,
                payload.target_type, start, payload.end_date, payload.is_active, actor,
            )
            if updated is None:
                return None
            await _replace_roles(conn, ann_id, payload.role_ids if payload.target_type == "roles" else [])
    return await get_announcement(payload.tenant_id, ann_id)


async def set_status(
    tenant_id: str, ann_id: int, is_active: bool, actor: str
) -> AnnouncementDetail | None:
    async with get_isf_auth_pool().acquire() as conn:
        updated = await conn.fetchval(
            "UPDATE isf_auth.announcement SET is_active=$3, updated_by=$4, updated_at=NOW() "
            "WHERE id=$1 AND tenant_id=$2 RETURNING id",
            ann_id, tenant_id, is_active, actor,
        )
    if updated is None:
        return None
    return await get_announcement(tenant_id, ann_id)


async def delete_announcement(tenant_id: str, ann_id: int) -> bool:
    async with get_isf_auth_pool().acquire() as conn:
        deleted = await conn.fetchval(
            "DELETE FROM isf_auth.announcement WHERE id=$1 AND tenant_id=$2 RETURNING id",
            ann_id, tenant_id,
        )
    return deleted is not None


# ── Jalur user ───────────────────────────────────────────────────────────────

def _valid_days(value, default: int, *, allow_zero: bool) -> int:
    """Nilai parameter (double precision, bisa NULL/NaN/negatif) → int hari; tak valid → default."""
    try:
        f = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(f) or f < 0 or (f == 0 and not allow_zero) or f > 36500:
        return default
    return int(f)


def _fmt_dmy(d: date) -> str:
    return d.strftime("%d-%m-%Y")


def compute_password_expiry(
    changed_at: datetime | None, today: date, exp_days: int, warn_days: int
) -> ActiveAnnouncementOut | None:
    """Item pengingat rotasi password bila sisa hari <= `warn_days`; selain itu None.

    Tanggal kedaluwarsa = tanggal ganti password (WIB) + `exp_days`; sisa = expires − today.
    sisa > 0 → warning; sisa <= 0 (hari ini / sudah lewat) → critical. Hanya pengingat (tidak memblokir login).
    """
    if changed_at is None:
        return None
    if changed_at.tzinfo is None:
        changed_at = changed_at.replace(tzinfo=timezone.utc)
    expires = changed_at.astimezone(_WIB).date() + timedelta(days=exp_days)
    left = (expires - today).days
    if left > warn_days:
        return None
    if left > 0:
        level, title = "warning", "Password segera kedaluwarsa"
        body = (
            f"Password Anda akan kedaluwarsa pada {_fmt_dmy(expires)} (sisa {left} hari lagi). "
            "Harap segera ganti password."
        )
    elif left == 0:
        level, title = "critical", "Password kedaluwarsa hari ini"
        body = (
            f"Password Anda kedaluwarsa hari ini ({_fmt_dmy(expires)}). "
            "Harap segera ganti password."
        )
    else:
        level, title = "critical", "Password sudah kedaluwarsa"
        body = (
            f"Password Anda sudah kedaluwarsa sejak {_fmt_dmy(expires)} "
            f"({-left} hari yang lalu). Harap segera ganti password."
        )
    return ActiveAnnouncementOut(
        kind="password_expiry", id=None, title=title, body=body, level=level,
        days_left=left, expires_at=expires,
    )


async def _password_policy() -> tuple[int, int]:
    rows = await fetch_all(
        "SELECT kode_parameter, nilai_parameter FROM enterprise.parameterglobal "
        "WHERE kode_parameter IN ('PWD_EXP', 'WAR_PWD')"
    )
    vals = {r["kode_parameter"]: r["nilai_parameter"] for r in rows}
    return (
        _valid_days(vals.get("PWD_EXP"), DEFAULT_PWD_EXP_DAYS, allow_zero=False),
        _valid_days(vals.get("WAR_PWD"), DEFAULT_PWD_WARN_DAYS, allow_zero=True),
    )


async def password_expiry_item(user_id: str, today: date) -> ActiveAnnouncementOut | None:
    """Gagal membaca kebijakan/kredensial tidak boleh menggagalkan antrean pengumuman."""
    try:
        exp_days, warn_days = await _password_policy()
        async with get_isf_auth_pool().acquire() as conn:
            changed_at = await conn.fetchval(
                "SELECT password_changed_at FROM isf_auth.user_credentials WHERE user_id = $1",
                user_id,
            )
        return compute_password_expiry(changed_at, today, exp_days, warn_days)
    except Exception:  # noqa: BLE001 — pengingat bersifat best-effort
        logger.warning("password_expiry_item gagal untuk user_id=%s", user_id, exc_info=True)
        return None


async def list_active(user_id: str, tenant_id: str, roles: list[str]) -> list[ActiveAnnouncementOut]:
    """Antrean modal: pengingat rotasi password (bila di jendela peringatan) lalu pengumuman
    terlihat & belum dibaca user, urut critical→warning→info."""
    today = jakarta_today()
    async with get_isf_auth_pool().acquire() as conn:
        rows = await conn.fetch(
            "SELECT a.id, a.title, a.body, a.level, a.start_date, a.end_date "
            f"FROM isf_auth.announcement a WHERE {_VISIBLE_BASE} "
            "AND NOT EXISTS (SELECT 1 FROM isf_auth.announcement_read x "
            "WHERE x.announcement_id = a.id AND x.user_id = $4) "
            "ORDER BY CASE a.level WHEN 'critical' THEN 0 WHEN 'warning' THEN 1 ELSE 2 END, "
            "a.start_date DESC, a.id DESC "
            f"LIMIT {ACTIVE_LIMIT}",
            tenant_id, today, _norm_roles(roles), user_id,
        )
    items = [ActiveAnnouncementOut(kind="announcement", **dict(r)) for r in rows]
    system = await password_expiry_item(user_id, today)
    return ([system] if system else []) + items


async def _visible_to(conn, ann_id: int, tenant_id: str, roles: list[str]) -> bool:
    row = await conn.fetchval(
        f"SELECT 1 FROM isf_auth.announcement a WHERE a.id = $4 AND {_VISIBLE_BASE}",
        tenant_id, jakarta_today(), _norm_roles(roles), ann_id,
    )
    return row is not None


async def mark_read(ann_id: int, user_id: str, tenant_id: str, roles: list[str]) -> bool:
    """Idempoten. False bila pengumuman tidak terlihat oleh user (→ 404 di router)."""
    async with get_isf_auth_pool().acquire() as conn:
        if not await _visible_to(conn, ann_id, tenant_id, roles):
            return False
        await conn.execute(
            "INSERT INTO isf_auth.announcement_read (announcement_id, user_id) VALUES ($1, $2) "
            "ON CONFLICT DO NOTHING",
            ann_id, user_id,
        )
    return True
