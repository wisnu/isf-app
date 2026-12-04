"""Branch service — Cabang CRUD (portal wakaf, `mziss_wakaf.enterprise.cabang`).

Port dari apps_zakat `appadmin/branch`. Skema `enterprise.cabang` wakaf identik dengan
zakat (diverifikasi via information_schema 2026-12-04); tidak ada kolom
`user_perbarui`/`tanggal_perbarui`, jadi update/aktivasi tidak menyimpan pelaku.
"""

from __future__ import annotations

from datetime import datetime

import asyncpg

from app.modules.appadmin.branch.schema import (
    BranchCreateRequest,
    BranchDetail,
    BranchListItem,
    BranchUpdateRequest,
    ParentBranchItem,
)
from app.shared.db import execute, fetch_all, fetch_one, get_pool

# Tipe cabang "utama" (status_cabang='B', tanpa induk).
MAIN_BRANCH_TYPES = ("CU", "PO")

_DETAIL_SQL = (
    "SELECT "
    "c.kode_cabang, c.nama_cabang, c.tipe_cabang, c.status_cabang, c.kode_cabang_induk, "
    "ci.nama_cabang AS parent_branch_name, c.status_aktif, c.status_akses, "
    "c.kantor_nama, c.kantor_npwp, c.kantor_alamat, c.kantor_kode_pos, "
    "c.kantor_telepon1, c.kantor_telepon2, c.kantor_telepon3, c.user_input, "
    "CAST(c.tanggal_input AS VARCHAR) AS tanggal_input "
    "FROM enterprise.cabang c "
    "LEFT JOIN enterprise.cabang ci ON ci.kode_cabang = c.kode_cabang_induk "
    "WHERE c.kode_cabang = $1"
)


def _status_and_parent(branch_type: str, parent_branch_code: str | None) -> tuple[str, str | None]:
    """status_cabang 'B' (utama, induk dipaksa NULL) untuk CU/PO, selain itu 'S'."""
    if branch_type in MAIN_BRANCH_TYPES:
        return "B", None
    return "S", parent_branch_code


async def list_branches(
    page: int = 1,
    limit: int = 25,
    status_aktif: str | None = "T",
    keyword: str | None = None,
) -> tuple[list[BranchListItem], int]:
    """List cabang. status_aktif 'T'/'F'/None(semua); keyword ILIKE kode/nama."""
    offset = (page - 1) * limit
    where_parts: list[str] = []
    params: list = []

    if status_aktif:
        params.append(status_aktif)
        where_parts.append(f"c.status_aktif = ${len(params)}")
    if keyword:
        params.append(f"%{keyword}%")
        idx = len(params)
        where_parts.append(f"(c.kode_cabang ILIKE ${idx} OR c.nama_cabang ILIKE ${idx})")

    where = " WHERE " + " AND ".join(where_parts) if where_parts else ""
    limit_idx, offset_idx = len(params) + 1, len(params) + 2
    rows = await fetch_all(
        "SELECT c.kode_cabang, c.nama_cabang, c.tipe_cabang, c.status_cabang, "
        "c.kode_cabang_induk, ci.nama_cabang AS parent_branch_name, c.status_aktif "
        "FROM enterprise.cabang c "
        "LEFT JOIN enterprise.cabang ci ON ci.kode_cabang = c.kode_cabang_induk"
        f"{where} ORDER BY c.kode_cabang ASC LIMIT ${limit_idx} OFFSET ${offset_idx}",
        *params, limit, offset,
    )
    count_row = await fetch_one("SELECT COUNT(*) AS cnt FROM enterprise.cabang c" + where, *params)
    total = count_row["cnt"] if count_row else 0

    items = [
        BranchListItem(
            branch_code=r["kode_cabang"],
            branch_name=r["nama_cabang"] or "",
            branch_type=r["tipe_cabang"],
            branch_status=r["status_cabang"],
            parent_branch_code=r["kode_cabang_induk"],
            parent_branch_name=r["parent_branch_name"],
            is_active=r["status_aktif"] == "T",
        )
        for r in rows
    ]
    return items, total


async def list_parent_branches() -> list[ParentBranchItem]:
    """Dropdown induk — cabang aktif berstatus utama / tipe CU, PO, NO."""
    rows = await fetch_all(
        "SELECT kode_cabang, nama_cabang FROM enterprise.cabang "
        "WHERE status_aktif = 'T' AND (status_cabang = 'B' OR tipe_cabang IN ('CU', 'PO', 'NO')) "
        "ORDER BY kode_cabang ASC"
    )
    return [ParentBranchItem(branch_code=r["kode_cabang"], branch_name=r["nama_cabang"] or "") for r in rows]


async def get_branch(branch_code: str) -> BranchDetail | None:
    row = await fetch_one(_DETAIL_SQL, branch_code)
    if not row:
        return None
    return BranchDetail(
        branch_code=row["kode_cabang"],
        branch_name=row["nama_cabang"] or "",
        branch_type=row["tipe_cabang"],
        branch_status=row["status_cabang"],
        parent_branch_code=row["kode_cabang_induk"],
        parent_branch_name=row["parent_branch_name"],
        is_active=row["status_aktif"] == "T",
        office_name=row["kantor_nama"],
        office_npwp=row["kantor_npwp"],
        office_address=row["kantor_alamat"],
        office_postal_code=row["kantor_kode_pos"],
        office_phone1=row["kantor_telepon1"],
        office_phone2=row["kantor_telepon2"],
        office_phone3=row["kantor_telepon3"],
        access_status=row["status_akses"],
        created_by=row["user_input"],
        created_at=row["tanggal_input"],
    )


async def create_branch(payload: BranchCreateRequest, inputer_id: str) -> BranchDetail:
    """Insert cabang baru (status_aktif 'T', status_otorisasi '1', status_akses 'O').

    Cek duplikat + INSERT dalam satu transaksi; balapan dua request dengan kode sama
    ditangkap lewat PK → ValueError (409 di router).
    """
    branch_code = payload.branch_code.strip()
    status_cabang, kode_cabang_induk = _status_and_parent(payload.branch_type, payload.parent_branch_code)
    try:
        async with get_pool().acquire() as conn:
            async with conn.transaction():
                existing = await conn.fetchrow(
                    "SELECT kode_cabang FROM enterprise.cabang WHERE kode_cabang = $1", branch_code
                )
                if existing:
                    raise ValueError(f"Kode cabang {branch_code} sudah ada")
                await conn.execute(
                    "INSERT INTO enterprise.cabang ("
                    "kode_cabang, nama_cabang, tipe_cabang, status_cabang, kode_cabang_induk, "
                    "status_aktif, status_otorisasi, status_akses, kantor_nama, kantor_npwp, "
                    "kantor_alamat, kantor_kode_pos, kantor_telepon1, kantor_telepon2, "
                    "kantor_telepon3, tanggal_input, user_input, terminal_input"
                    ") VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18)",
                    branch_code, payload.branch_name, payload.branch_type, status_cabang,
                    kode_cabang_induk, "T", "1", "O", payload.office_name, payload.office_npwp,
                    payload.office_address, payload.office_postal_code, payload.office_phone1,
                    payload.office_phone2, payload.office_phone3, datetime.now(), inputer_id,
                    "isf-app",
                )
    except asyncpg.UniqueViolationError as exc:
        raise ValueError(f"Kode cabang {branch_code} sudah ada") from exc

    result = await get_branch(branch_code)
    assert result is not None
    return result


async def update_branch(branch_code: str, payload: BranchUpdateRequest) -> BranchDetail | None:
    """Update cabang (kode_cabang tetap). None bila cabang tidak ada."""
    status_cabang, kode_cabang_induk = _status_and_parent(payload.branch_type, payload.parent_branch_code)
    await execute(
        "UPDATE enterprise.cabang SET nama_cabang = $1, tipe_cabang = $2, status_cabang = $3, "
        "kode_cabang_induk = $4, kantor_nama = $5, kantor_npwp = $6, kantor_alamat = $7, "
        "kantor_kode_pos = $8, kantor_telepon1 = $9, kantor_telepon2 = $10, kantor_telepon3 = $11 "
        "WHERE kode_cabang = $12",
        payload.branch_name, payload.branch_type, status_cabang, kode_cabang_induk,
        payload.office_name, payload.office_npwp, payload.office_address,
        payload.office_postal_code, payload.office_phone1, payload.office_phone2,
        payload.office_phone3, branch_code,
    )
    return await get_branch(branch_code)


async def set_branch_active(branch_code: str, active: bool) -> BranchDetail | None:
    await execute(
        "UPDATE enterprise.cabang SET status_aktif = $1 WHERE kode_cabang = $2",
        "T" if active else "F", branch_code,
    )
    return await get_branch(branch_code)
