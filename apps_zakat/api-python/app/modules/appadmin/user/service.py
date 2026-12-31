"""User management service.

enterprise.userapp   — business pool (mziss_laz)
isf_auth.users       — auth pool (isf_auth_zakat)
isf_auth.user_credentials — password hashes
isf_auth.tenant_memberships — tenant assignments

On create: insert into both pools atomically (best-effort; enterprise first, then auth).
id_user in enterprise == id in isf_auth.users == username (uppercase).
BFF is responsible for password hashing (bcrypt); api-python only stores the hash.
"""

from __future__ import annotations

from datetime import datetime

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
from app.shared.db import execute, fetch_all, fetch_all_isf_auth, fetch_one, get_isf_auth_pool, get_pool

DEFAULT_TENANT = "perusahaan_a"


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
        idx = len(params) + 1
        where_parts.append(f"(u.id_user ILIKE ${idx} OR u.nama_user ILIKE ${idx})")
        params.append(f"%{keyword}%")

    if status == "active":
        where_parts.append("u.status_profil = 'A'")
    elif status == "inactive":
        where_parts.append("u.status_profil = 'T'")

    if is_locked is True:
        where_parts.append("u.kunci_akses = 'T'")
    elif is_locked is False:
        where_parts.append("u.kunci_akses = 'F'")

    where = " WHERE " + " AND ".join(where_parts) if where_parts else ""

    limit_idx = len(params) + 1
    offset_idx = len(params) + 2
    rows = await fetch_all(
        "SELECT u.id_user, u.nama_user, u.status_profil, u.kunci_akses, "
        "u.kode_cabang, u.tipe_akses_cabang "
        "FROM enterprise.userapp u"
        f"{where} ORDER BY u.id_user ASC LIMIT ${limit_idx} OFFSET ${offset_idx}",
        *params, limit, offset,
    )
    count_row = await fetch_one(
        "SELECT COUNT(*) AS cnt FROM enterprise.userapp u" + where, *params
    )
    total = count_row["cnt"] if count_row else 0

    user_ids = [r["id_user"] for r in rows]
    role_map: dict[str, list[str]] = {uid: [] for uid in user_ids}
    if user_ids:
        role_rows = await fetch_all(
            "SELECT id_user, id_peran FROM enterprise.listperanuser "
            "WHERE id_user = ANY($1::text[]) ORDER BY id_user, id_peran",
            user_ids,
        )
        for rr in role_rows:
            role_map[rr["id_user"]].append(rr["id_peran"])

    items = [
        UserListItem(
            user_id=r["id_user"],
            display_name=r["nama_user"] or "",
            status="active" if r["status_profil"] == "A" else "inactive",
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
        status="active" if row["status_profil"] == "A" else "inactive",
        is_locked=row["kunci_akses"] == "T",
        primary_branch=row["kode_cabang"],
        branch_access="all" if row["tipe_akses_cabang"] == "S" else "single",
        roles=[{"role_id": r["id_peran"], "role_name": r["nama_peran"] or r["id_peran"]} for r in role_rows],
        allowed_branches=[b["kode_cabang"] for b in branch_rows],
    )


async def _ensure_auth_user(conn, username: str, display_name: str, status: str = "active") -> str:
    """`isf_auth.users.id` untuk `username` (= id_user enterprise, uppercase).

    Beberapa user seed punya `id` acak (`usr_…`), jadi baris dicari lewat `username`, bukan
    `id`. Bila belum ada, dibuat dengan id = username + membership tenant default
    (pola sama dengan portal wakaf)."""
    auth_id = await conn.fetchval("SELECT id FROM isf_auth.users WHERE username = $1", username)
    if auth_id is None:
        auth_id = username
        await conn.execute(
            "INSERT INTO isf_auth.users (id, username, display_name, status) "
            "VALUES ($1, $2, $3, $4)",
            auth_id, username, display_name, status,
        )
    await conn.execute(
        "INSERT INTO isf_auth.tenant_memberships (user_id, tenant_id, is_default) "
        "VALUES ($1, $2, $3) ON CONFLICT DO NOTHING",
        auth_id, DEFAULT_TENANT, True,
    )
    return auth_id


async def create_user(payload: UserCreateRequest) -> UserDetail:
    user_id = payload.user_id.strip().upper()

    existing = await fetch_one("SELECT id_user FROM enterprise.userapp WHERE id_user = $1", user_id)
    if existing:
        raise ValueError(f"ID User '{user_id}' sudah terdaftar")

    branch_access_code = "S" if payload.branch_access == "all" else "T"
    now = datetime.now()

    async with get_pool().acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                "INSERT INTO enterprise.userapp "
                "(id_user, nama_user, status_profil, kunci_akses, kode_cabang, "
                "tipe_akses_cabang, level_user, maksimum_jumlah_login, "
                "tanggal_didaftarkan, user_input, terminal_input) "
                "VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)",
                user_id, payload.display_name, "A", "F", payload.primary_branch,
                branch_access_code, 1, 1, now, payload.created_by, "isf-app",
            )
            if payload.roles:
                await conn.executemany(
                    "INSERT INTO enterprise.listperanuser (id_peran, id_user, level_peranuser) "
                    "VALUES ($1, $2, $3) ON CONFLICT DO NOTHING",
                    [(role_id, user_id, 1) for role_id in payload.roles],
                )
            branches = list({payload.primary_branch, *payload.branches})
            if branches:
                await conn.executemany(
                    "INSERT INTO enterprise.listcabangdiizinkan (id_user, kode_cabang) "
                    "VALUES ($1, $2) ON CONFLICT DO NOTHING",
                    [(user_id, b) for b in branches],
                )
            # Auto-create limit row (jenis_limit='O') — mirrors legacy CreateLimitTransaksi()
            existing_limit = await conn.fetchval(
                "SELECT COUNT(*) FROM enterprise.limittransaksi WHERE id_user=$1 AND jenis_limit='O'",
                user_id,
            )
            if not existing_limit:
                await conn.execute(
                    "INSERT INTO enterprise.limittransaksi "
                    "(id_limit_transaksi, id_user, jenis_limit, nilai_limit, nilai_limit_akumulasi, jumlah_item_limit) "
                    "VALUES (nextval('enterprise.seq_limittransaksi'), $1, 'O', 0, 0, 0)",
                    user_id,
                )

    isf_pool = get_isf_auth_pool()
    async with isf_pool.acquire() as conn:
        async with conn.transaction():
            auth_id = await _ensure_auth_user(conn, user_id, payload.display_name)
            await conn.execute(
                "INSERT INTO isf_auth.user_credentials (user_id, password_hash, password_changed_at) "
                "VALUES ($1, $2, NOW()) ON CONFLICT (user_id) DO UPDATE SET "
                "password_hash = EXCLUDED.password_hash, password_changed_at = NOW()",
                auth_id, payload.password_hash,
            )

    result = await get_user(user_id)
    assert result is not None
    return result


async def update_user(user_id: str, payload: UserUpdateRequest) -> UserDetail:
    branch_access_code = "S" if payload.branch_access == "all" else "T"
    await execute(
        "UPDATE enterprise.userapp SET nama_user=$1, kode_cabang=$2, tipe_akses_cabang=$3, "
        "user_perbarui=$4, tanggal_perbarui=$5 WHERE id_user=$6",
        payload.display_name, payload.primary_branch, branch_access_code,
        payload.updated_by, datetime.now(), user_id,
    )
    async with get_isf_auth_pool().acquire() as conn:
        await conn.execute(
            "UPDATE isf_auth.users SET display_name=$1 WHERE username=$2",
            payload.display_name, user_id.strip().upper(),
        )
    result = await get_user(user_id)
    assert result is not None
    return result


async def _check_known(conn, *, roles: list[str], branch: str) -> None:
    """Tolak id_peran / kode_cabang yang tidak ada (ValueError → 400 di router)."""
    if roles:
        known = await conn.fetch(
            "SELECT id_peran FROM enterprise.peran WHERE id_peran = ANY(CAST($1 AS text[]))", roles
        )
        missing = sorted(set(roles) - {r["id_peran"] for r in known})
        if missing:
            raise ValueError(f"Role tidak dikenal: {', '.join(missing)}")
    if not await conn.fetchval("SELECT 1 FROM enterprise.cabang WHERE kode_cabang = $1", branch):
        raise ValueError(f"Cabang tidak dikenal: {branch}")


async def update_user_profile(user_id: str, payload: UserProfileUpdateRequest) -> UserDetail:
    """Data user + role dalam satu transaksi DB bisnis: gagal di mana pun → tidak ada yang tersimpan.

    `listcabangdiizinkan` tidak dihapus (data legacy tetap); cabang utama hanya ditambahkan
    bila belum ada, sama seperti saat user dibuat. `isf_auth.users.display_name` ada di DB lain,
    jadi disinkronkan setelah commit (kosmetik — nama sumber kebenaran tetap di enterprise.userapp).
    """
    branch_access_code = "S" if payload.branch_access == "all" else "T"
    roles = sorted({r.strip().upper() for r in payload.roles if r and r.strip()})
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            await _check_known(conn, roles=roles, branch=payload.primary_branch)
            await conn.execute(
                "UPDATE enterprise.userapp SET nama_user=$1, kode_cabang=$2, tipe_akses_cabang=$3, "
                "user_perbarui=$4, tanggal_perbarui=$5 WHERE id_user=$6",
                payload.display_name, payload.primary_branch, branch_access_code,
                payload.updated_by, datetime.now(), user_id,
            )
            await conn.execute("DELETE FROM enterprise.listperanuser WHERE id_user=$1", user_id)
            if roles:
                await conn.executemany(
                    "INSERT INTO enterprise.listperanuser (id_peran, id_user, level_peranuser) "
                    "VALUES ($1, $2, 1) ON CONFLICT DO NOTHING",
                    [(role_id, user_id) for role_id in roles],
                )
            await conn.execute(
                "INSERT INTO enterprise.listcabangdiizinkan (id_user, kode_cabang) "
                "VALUES ($1, $2) ON CONFLICT DO NOTHING",
                user_id, payload.primary_branch,
            )
    async with get_isf_auth_pool().acquire() as conn:
        await conn.execute(
            "UPDATE isf_auth.users SET display_name=$1 WHERE username=$2",
            payload.display_name, user_id.strip().upper(),
        )
    result = await get_user(user_id)
    assert result is not None
    return result


async def update_user_status(user_id: str, payload: UserStatusRequest) -> UserDetail:
    status_code = "A" if payload.status == "active" else "T"
    await execute(
        "UPDATE enterprise.userapp SET status_profil=$1, user_perbarui=$2, tanggal_perbarui=$3 "
        "WHERE id_user=$4",
        status_code, payload.updated_by, datetime.now(), user_id,
    )
    isf_status = "active" if payload.status == "active" else "inactive"
    async with get_isf_auth_pool().acquire() as conn:
        await conn.execute(
            "UPDATE isf_auth.users SET status=$1 WHERE username=$2", isf_status, user_id.strip().upper()
        )
    result = await get_user(user_id)
    assert result is not None
    return result


async def reset_user_password(user_id: str, payload: UserPasswordRequest) -> None:
    username = user_id.strip().upper()
    async with get_isf_auth_pool().acquire() as conn:
        async with conn.transaction():
            # User legacy tanpa baris isf_auth dibuatkan; user seed ber-id `usr_…` dipakai id-nya.
            auth_id = await _ensure_auth_user(conn, username, username)
            await conn.execute(
                "INSERT INTO isf_auth.user_credentials (user_id, password_hash, password_changed_at) "
                "VALUES ($1, $2, NOW()) ON CONFLICT (user_id) DO UPDATE SET "
                "password_hash=EXCLUDED.password_hash, password_changed_at=NOW(), updated_at=NOW()",
                auth_id, payload.password_hash,
            )


async def update_user_roles(user_id: str, payload: UserRolesRequest) -> UserDetail:
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            await conn.execute("DELETE FROM enterprise.listperanuser WHERE id_user=$1", user_id)
            if payload.roles:
                await conn.executemany(
                    "INSERT INTO enterprise.listperanuser (id_peran, id_user, level_peranuser) "
                    "VALUES ($1, $2, 1) ON CONFLICT DO NOTHING",
                    [(role_id, user_id) for role_id in payload.roles],
                )
    result = await get_user(user_id)
    assert result is not None
    return result


async def update_user_branches(user_id: str, payload: UserBranchesRequest) -> UserDetail:
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            await conn.execute("DELETE FROM enterprise.listcabangdiizinkan WHERE id_user=$1", user_id)
            if payload.branches:
                await conn.executemany(
                    "INSERT INTO enterprise.listcabangdiizinkan (id_user, kode_cabang) "
                    "VALUES ($1, $2) ON CONFLICT DO NOTHING",
                    [(user_id, b) for b in payload.branches],
                )
    result = await get_user(user_id)
    assert result is not None
    return result


# ── Limit Transaksi ──────────────────────────────────────────────────────────

JENIS_LIMIT_LABEL = {
    "O": "Limit Otorisasi Otomatis",
    "T": "Limit Transaksi",
}


async def get_user_limits(user_id: str) -> list[UserLimitItem]:
    rows = await fetch_all(
        "SELECT lt.jenis_limit, lt.nilai_limit, "
        "COALESCE(ARRAY_AGG(tt.transactioncode ORDER BY tt.transactioncode) "
        "  FILTER (WHERE tt.transactioncode IS NOT NULL), ARRAY[]::text[]) AS tx_codes "
        "FROM enterprise.limittransaksi lt "
        "LEFT JOIN transaction.transactiontype tt USING (jenis_limit) "
        "WHERE lt.id_user = UPPER($1) "
        "GROUP BY lt.jenis_limit, lt.nilai_limit "
        "ORDER BY lt.jenis_limit",
        user_id,
    )
    return [
        UserLimitItem(
            jenis_limit=r["jenis_limit"],
            nilai_limit=float(r["nilai_limit"] or 0),
            entity_labels=list(r["tx_codes"] or []),
        )
        for r in rows
    ]


async def update_user_limits(user_id: str, payload: UserLimitsUpdateRequest) -> list[UserLimitItem]:
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            for item in payload.limits:
                jenis = item.get("jenis_limit", "O")
                nilai = float(item.get("nilai_limit", 0))
                # Update existing row, or insert if none
                updated = await conn.execute(
                    "UPDATE enterprise.limittransaksi SET nilai_limit=$1 "
                    "WHERE id_user=$2 AND jenis_limit=$3",
                    nilai, user_id, jenis,
                )
                if updated == "UPDATE 0":
                    await conn.execute(
                        "INSERT INTO enterprise.limittransaksi "
                        "(id_limit_transaksi, id_user, jenis_limit, nilai_limit, nilai_limit_akumulasi, jumlah_item_limit) "
                        "VALUES (nextval('enterprise.seq_limittransaksi'), $1, $2, $3, 0, 0)",
                        user_id, jenis, nilai,
                    )
    return await get_user_limits(user_id)
