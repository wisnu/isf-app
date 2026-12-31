"""User management service — portal wakaf.

enterprise.userapp / listperanuser / listcabangdiizinkan / limittransaksi — business pool (mziss_wakaf)
isf_auth.users / user_credentials / tenant_memberships                  — auth pool (isf_auth_wakaf)

Port dari apps_zakat `appadmin/user`. Perbedaan yang disengaja (skema wakaf diverifikasi
via information_schema 2026-12-04):

- `transaction.transactiontype` wakaf TIDAK punya kolom `jenis_limit` → `entity_labels`
  limit selalu `[]` (tidak ada JOIN).
- `enterprise.limittransaksi.id_limit_transaksi` NOT NULL tanpa default → INSERT memakai
  `nextval('enterprise.seq_limittransaksi')` (zakat INSERT tanpa id → NOT NULL violation).
- Baris `isf_auth.users` dicari lewat `username` (= id_user enterprise, uppercase), bukan
  `id`: beberapa user seed punya `id` acak (`usr_…`). Login BFF juga mencari by username.
- Tulis dua DB: transaksi isf_auth bersarang di dalam transaksi enterprise — bila tulis
  isf_auth gagal, tulis enterprise ikut di-rollback. (Bukan 2PC: sisa jendela hanya bila
  commit enterprise gagal setelah isf_auth commit.)

id_user enterprise == isf_auth.users.username (uppercase). BFF yang meng-hash password
(bcrypt); api-python hanya menyimpan hash.
"""

from __future__ import annotations

from datetime import datetime

import asyncpg

from app.modules.appadmin.user.schema import (
    UserBranchesRequest,
    UserCreateRequest,
    UserDetail,
    UserLimitItem,
    UserLimitsUpdateRequest,
    UserListItem,
    UserPasswordRequest,
    UserProfileUpdateRequest,
    UserRolesRequest,
    UserStatusRequest,
    UserUpdateRequest,
)
from app.shared.db import fetch_all, fetch_one, get_isf_auth_pool, get_pool

DEFAULT_TENANT = "perusahaan_a"
TERMINAL = "isf-app"

_STATUS_TO_CODE = {"active": "A", "inactive": "T"}


class DuplicateUserError(ValueError):
    """id_user sudah terdaftar (409)."""


class UserNotFoundError(LookupError):
    """User hilang di antara cek router dan tulis (404)."""


def _branch_access_code(branch_access: str) -> str:
    """'all' → 'S' (Seluruh), selain itu 'T' (Tunggal)."""
    return "S" if branch_access == "all" else "T"


def _status_label(code: str | None) -> str:
    return "active" if code == "A" else "inactive"


# ── Read ─────────────────────────────────────────────────────────────────────


async def list_users(
    page: int = 1,
    limit: int = 25,
    keyword: str | None = None,
    status: str | None = None,
    is_locked: bool | None = None,
) -> tuple[list[UserListItem], int]:
    offset = (page - 1) * limit
    where_parts: list[str] = []
    params: list = []

    if keyword:
        params.append(f"%{keyword}%")
        idx = len(params)
        where_parts.append(f"(u.id_user ILIKE ${idx} OR u.nama_user ILIKE ${idx})")
    if status in _STATUS_TO_CODE:
        params.append(_STATUS_TO_CODE[status])
        where_parts.append(f"u.status_profil = ${len(params)}")
    if is_locked is not None:
        params.append("T" if is_locked else "F")
        where_parts.append(f"u.kunci_akses = ${len(params)}")

    where = " WHERE " + " AND ".join(where_parts) if where_parts else ""
    limit_idx, offset_idx = len(params) + 1, len(params) + 2
    rows = await fetch_all(
        "SELECT u.id_user, u.nama_user, u.status_profil, u.kunci_akses, "
        "u.kode_cabang, u.tipe_akses_cabang "
        "FROM enterprise.userapp u"
        f"{where} ORDER BY u.id_user ASC LIMIT ${limit_idx} OFFSET ${offset_idx}",
        *params, limit, offset,
    )
    count_row = await fetch_one("SELECT COUNT(*) AS cnt FROM enterprise.userapp u" + where, *params)
    total = count_row["cnt"] if count_row else 0

    user_ids = [r["id_user"] for r in rows]
    role_map: dict[str, list[str]] = {uid: [] for uid in user_ids}
    if user_ids:
        role_rows = await fetch_all(
            "SELECT id_user, id_peran FROM enterprise.listperanuser "
            "WHERE id_user = ANY(CAST($1 AS text[])) ORDER BY id_user, id_peran",
            user_ids,
        )
        for rr in role_rows:
            role_map.setdefault(rr["id_user"], []).append(rr["id_peran"])

    items = [
        UserListItem(
            user_id=r["id_user"],
            display_name=r["nama_user"] or "",
            status=_status_label(r["status_profil"]),
            is_locked=r["kunci_akses"] == "T",
            primary_branch=r["kode_cabang"],
            branch_access="all" if r["tipe_akses_cabang"] == "S" else "single",
            role_ids=role_map.get(r["id_user"], []),
        )
        for r in rows
    ]
    return items, total


async def get_user(user_id: str) -> UserDetail | None:
    row = await fetch_one(
        "SELECT u.id_user, u.nama_user, u.status_profil, u.kunci_akses, "
        "u.kode_cabang, u.tipe_akses_cabang "
        "FROM enterprise.userapp u WHERE u.id_user = $1",
        user_id,
    )
    if not row:
        return None

    role_rows = await fetch_all(
        "SELECT lpu.id_peran, p.nama_peran "
        "FROM enterprise.listperanuser lpu "
        "LEFT JOIN enterprise.peran p USING (id_peran) "
        "WHERE lpu.id_user = $1 ORDER BY lpu.id_peran",
        user_id,
    )
    branch_rows = await fetch_all(
        "SELECT kode_cabang FROM enterprise.listcabangdiizinkan WHERE id_user = $1 ORDER BY kode_cabang",
        user_id,
    )
    return UserDetail(
        user_id=row["id_user"],
        display_name=row["nama_user"] or "",
        status=_status_label(row["status_profil"]),
        is_locked=row["kunci_akses"] == "T",
        primary_branch=row["kode_cabang"],
        branch_access="all" if row["tipe_akses_cabang"] == "S" else "single",
        roles=[{"role_id": r["id_peran"], "role_name": r["nama_peran"] or r["id_peran"]} for r in role_rows],
        allowed_branches=[b["kode_cabang"] for b in branch_rows],
    )


async def _require_user(user_id: str) -> UserDetail:
    result = await get_user(user_id)
    if result is None:  # dihapus di antara cek router dan tulis — sangat jarang
        raise UserNotFoundError(f"User '{user_id}' tidak ditemukan")
    return result


# ── isf_auth helpers (conn = koneksi auth pool, di dalam transaksi) ─────────


async def _ensure_auth_user(conn, username: str, display_name: str, status: str) -> str:
    """Kembalikan `isf_auth.users.id` untuk `username`; buat baris (+ membership tenant
    default) bila belum ada. id baru = username (konvensi user buatan isf-app)."""
    auth_id = await conn.fetchval("SELECT id FROM isf_auth.users WHERE username = $1", username)
    if auth_id is None:
        auth_id = await conn.fetchval(
            "INSERT INTO isf_auth.users (id, username, display_name, status) "
            "VALUES ($1, $1, $2, $3) RETURNING id",
            username, display_name, status,
        )
    await conn.execute(
        "INSERT INTO isf_auth.tenant_memberships (user_id, tenant_id, is_default) "
        "VALUES ($1, $2, TRUE) ON CONFLICT DO NOTHING",
        auth_id, DEFAULT_TENANT,
    )
    return auth_id


async def _set_password(conn, auth_id: str, password_hash: str) -> None:
    await conn.execute(
        "INSERT INTO isf_auth.user_credentials (user_id, password_hash) VALUES ($1, $2) "
        "ON CONFLICT (user_id) DO UPDATE SET password_hash = EXCLUDED.password_hash, updated_at = NOW()",
        auth_id, password_hash,
    )


async def _insert_limit(conn, user_id: str, jenis_limit: str, nilai_limit: float) -> None:
    await conn.execute(
        "INSERT INTO enterprise.limittransaksi "
        "(id_limit_transaksi, id_user, jenis_limit, nilai_limit, nilai_limit_akumulasi, jumlah_item_limit) "
        "VALUES (nextval('enterprise.seq_limittransaksi'), $1, $2, $3, 0, 0)",
        user_id, jenis_limit, nilai_limit,
    )


async def _check_known(conn, *, roles: list[str] = (), branches: list[str] = ()) -> None:
    """Tolak id_peran / kode_cabang yang tidak ada (ValueError → 400/409 di router)."""
    if roles:
        known = await conn.fetch(
            "SELECT id_peran FROM enterprise.peran WHERE id_peran = ANY(CAST($1 AS text[]))", list(roles)
        )
        missing = sorted(set(roles) - {r["id_peran"] for r in known})
        if missing:
            raise ValueError(f"Role tidak dikenal: {', '.join(missing)}")
    if branches:
        known = await conn.fetch(
            "SELECT kode_cabang FROM enterprise.cabang WHERE kode_cabang = ANY(CAST($1 AS text[]))",
            list(branches),
        )
        missing = sorted(set(branches) - {r["kode_cabang"] for r in known})
        if missing:
            raise ValueError(f"Cabang tidak dikenal: {', '.join(missing)}")


# ── Write ────────────────────────────────────────────────────────────────────


async def create_user(payload: UserCreateRequest) -> UserDetail:
    user_id = payload.user_id.strip().upper()
    if not user_id:
        raise ValueError("ID User wajib diisi")
    primary_branch = payload.primary_branch.strip()
    branches = sorted({primary_branch, *(b.strip() for b in payload.branches if b and b.strip())})
    roles = sorted({r.strip().upper() for r in payload.roles if r and r.strip()})

    try:
        async with get_pool().acquire() as conn:
            async with conn.transaction():
                if await conn.fetchval("SELECT 1 FROM enterprise.userapp WHERE id_user = $1", user_id):
                    raise DuplicateUserError(f"ID User '{user_id}' sudah terdaftar")
                await _check_known(conn, roles=roles, branches=branches)
                await conn.execute(
                    "INSERT INTO enterprise.userapp "
                    "(id_user, nama_user, status_profil, kunci_akses, kode_cabang, "
                    "tipe_akses_cabang, level_user, maksimum_jumlah_login, "
                    "tanggal_didaftarkan, user_input, terminal_input) "
                    "VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)",
                    user_id, payload.display_name, "A", "F", primary_branch,
                    _branch_access_code(payload.branch_access), 1, 1, datetime.now(),
                    payload.created_by, TERMINAL,
                )
                if roles:
                    await conn.executemany(
                        "INSERT INTO enterprise.listperanuser (id_peran, id_user, level_peranuser) "
                        "VALUES ($1, $2, 1) ON CONFLICT DO NOTHING",
                        [(role_id, user_id) for role_id in roles],
                    )
                await conn.executemany(
                    "INSERT INTO enterprise.listcabangdiizinkan (id_user, kode_cabang) "
                    "VALUES ($1, $2) ON CONFLICT DO NOTHING",
                    [(user_id, b) for b in branches],
                )
                # Limit otorisasi otomatis default 0 — legacy CreateLimitTransaksi().
                if not await conn.fetchval(
                    "SELECT 1 FROM enterprise.limittransaksi WHERE id_user = $1 AND jenis_limit = 'O'",
                    user_id,
                ):
                    await _insert_limit(conn, user_id, "O", 0)

                # isf_auth di dalam transaksi enterprise: gagal di sini → enterprise rollback.
                async with get_isf_auth_pool().acquire() as aconn:
                    async with aconn.transaction():
                        auth_id = await _ensure_auth_user(aconn, user_id, payload.display_name, "active")
                        await aconn.execute(
                            "UPDATE isf_auth.users SET display_name = $1 WHERE id = $2",
                            payload.display_name, auth_id,
                        )
                        await _set_password(aconn, auth_id, payload.password_hash)
    except asyncpg.UniqueViolationError as exc:
        raise DuplicateUserError(f"ID User '{user_id}' sudah terdaftar") from exc

    return await _require_user(user_id)


async def update_user(user_id: str, payload: UserUpdateRequest) -> UserDetail:
    primary_branch = payload.primary_branch.strip()
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            await _check_known(conn, branches=[primary_branch])
            await conn.execute(
                "UPDATE enterprise.userapp SET nama_user = $1, kode_cabang = $2, tipe_akses_cabang = $3, "
                "user_perbarui = $4, tanggal_perbarui = $5, terminal_perbarui = $6 WHERE id_user = $7",
                payload.display_name, primary_branch,
                _branch_access_code(payload.branch_access), payload.updated_by, datetime.now(),
                TERMINAL, user_id,
            )
            # Cabang utama selalu termasuk cabang yang diizinkan (sama dengan create).
            await conn.execute(
                "INSERT INTO enterprise.listcabangdiizinkan (id_user, kode_cabang) "
                "VALUES ($1, $2) ON CONFLICT DO NOTHING",
                user_id, primary_branch,
            )
            async with get_isf_auth_pool().acquire() as aconn:
                await aconn.execute(
                    "UPDATE isf_auth.users SET display_name = $1 WHERE username = $2",
                    payload.display_name, user_id,
                )
    return await _require_user(user_id)


async def update_user_profile(user_id: str, payload: UserProfileUpdateRequest) -> UserDetail:
    """Data user + role dalam satu transaksi (isf_auth bersarang, seperti `update_user`):
    gagal di mana pun → tidak ada yang tersimpan. `listcabangdiizinkan` tidak dihapus;
    cabang utama hanya ditambahkan bila belum ada."""
    primary_branch = payload.primary_branch.strip()
    roles = sorted({r.strip().upper() for r in payload.roles if r and r.strip()})
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            await _check_known(conn, roles=roles, branches=[primary_branch])
            await conn.execute(
                "UPDATE enterprise.userapp SET nama_user = $1, kode_cabang = $2, tipe_akses_cabang = $3, "
                "user_perbarui = $4, tanggal_perbarui = $5, terminal_perbarui = $6 WHERE id_user = $7",
                payload.display_name, primary_branch,
                _branch_access_code(payload.branch_access), payload.updated_by, datetime.now(),
                TERMINAL, user_id,
            )
            await conn.execute("DELETE FROM enterprise.listperanuser WHERE id_user = $1", user_id)
            if roles:
                await conn.executemany(
                    "INSERT INTO enterprise.listperanuser (id_peran, id_user, level_peranuser) "
                    "VALUES ($1, $2, 1) ON CONFLICT DO NOTHING",
                    [(role_id, user_id) for role_id in roles],
                )
            await conn.execute(
                "INSERT INTO enterprise.listcabangdiizinkan (id_user, kode_cabang) "
                "VALUES ($1, $2) ON CONFLICT DO NOTHING",
                user_id, primary_branch,
            )
            async with get_isf_auth_pool().acquire() as aconn:
                await aconn.execute(
                    "UPDATE isf_auth.users SET display_name = $1 WHERE username = $2",
                    payload.display_name, user_id,
                )
    return await _require_user(user_id)


async def update_user_status(user_id: str, payload: UserStatusRequest) -> UserDetail:
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                "UPDATE enterprise.userapp SET status_profil = $1, user_perbarui = $2, "
                "tanggal_perbarui = $3, terminal_perbarui = $4 WHERE id_user = $5",
                _STATUS_TO_CODE[payload.status], payload.updated_by, datetime.now(), TERMINAL, user_id,
            )
            async with get_isf_auth_pool().acquire() as aconn:
                await aconn.execute(
                    "UPDATE isf_auth.users SET status = $1 WHERE username = $2",
                    payload.status, user_id,
                )
    return await _require_user(user_id)


async def reset_user_password(user_id: str, payload: UserPasswordRequest) -> None:
    """Set hash password. User legacy yang belum punya baris isf_auth dibuatkan
    (status mengikuti status_profil enterprise) agar bisa login."""
    user = await _require_user(user_id)
    async with get_isf_auth_pool().acquire() as aconn:
        async with aconn.transaction():
            auth_id = await _ensure_auth_user(aconn, user_id, user.display_name, user.status)
            await _set_password(aconn, auth_id, payload.password_hash)


async def update_user_roles(user_id: str, payload: UserRolesRequest) -> UserDetail:
    roles = sorted({r.strip().upper() for r in payload.roles if r and r.strip()})
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            await _check_known(conn, roles=roles)
            await conn.execute("DELETE FROM enterprise.listperanuser WHERE id_user = $1", user_id)
            if roles:
                await conn.executemany(
                    "INSERT INTO enterprise.listperanuser (id_peran, id_user, level_peranuser) "
                    "VALUES ($1, $2, 1) ON CONFLICT DO NOTHING",
                    [(role_id, user_id) for role_id in roles],
                )
    return await _require_user(user_id)


async def update_user_branches(user_id: str, payload: UserBranchesRequest) -> UserDetail:
    requested = {b.strip() for b in payload.branches if b and b.strip()}
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            # Cabang utama selalu termasuk cabang yang diizinkan.
            primary = await conn.fetchval("SELECT kode_cabang FROM enterprise.userapp WHERE id_user = $1", user_id)
            branches = sorted(requested | ({primary} if primary else set()))
            await _check_known(conn, branches=branches)
            await conn.execute("DELETE FROM enterprise.listcabangdiizinkan WHERE id_user = $1", user_id)
            if branches:
                await conn.executemany(
                    "INSERT INTO enterprise.listcabangdiizinkan (id_user, kode_cabang) "
                    "VALUES ($1, $2) ON CONFLICT DO NOTHING",
                    [(user_id, b) for b in branches],
                )
    return await _require_user(user_id)


# ── Limit Transaksi ──────────────────────────────────────────────────────────

JENIS_LIMIT_LABEL = {
    "O": "Limit Otorisasi Otomatis",
    "T": "Limit Transaksi",
}


async def get_user_limits(user_id: str) -> list[UserLimitItem]:
    # Wakaf: transaction.transactiontype tidak punya kolom jenis_limit → entity_labels kosong.
    rows = await fetch_all(
        "SELECT jenis_limit, nilai_limit FROM enterprise.limittransaksi "
        "WHERE id_user = $1 ORDER BY jenis_limit",
        user_id,
    )
    return [
        UserLimitItem(jenis_limit=r["jenis_limit"], nilai_limit=float(r["nilai_limit"] or 0), entity_labels=[])
        for r in rows
    ]


async def update_user_limits(user_id: str, payload: UserLimitsUpdateRequest) -> list[UserLimitItem]:
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            for item in payload.limits:
                updated = await conn.execute(
                    "UPDATE enterprise.limittransaksi SET nilai_limit = $1 "
                    "WHERE id_user = $2 AND jenis_limit = $3",
                    item.nilai_limit, user_id, item.jenis_limit,
                )
                if updated == "UPDATE 0":
                    await _insert_limit(conn, user_id, item.jenis_limit, item.nilai_limit)
    return await get_user_limits(user_id)
