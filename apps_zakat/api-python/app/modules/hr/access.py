"""Kontrol akses PII karyawan (K5/D2) + scope cabang (D3) — ditegakkan di api-python.

BFF menentukan `pii_tier` dari role session dan mengirim `viewer_user_id` (dari session, bukan client):
  - `full`       : ADM/ADMIN/GA/SPVGA — semua karyawan (dalam scope cabang), semua kolom sesuai menu.
  - `supervisor` : MGR/GM/DIR — diri sendiri + bawahan langsung (`employee.supervisorid = viewer_emp`);
                   bawahan TANPA basic_salary/identity_number/account_no/foto TTD-paraf/keluarga/kontak pribadi.
  - `self`       : STAFF & lainnya (default fail-closed) — hanya profil sendiri.

`viewer_emp` = `personalia.logincorporate (login → employeeid)` (unik 1:1). Bila mapping tidak ada,
tier non-full TIDAK melihat siapa pun (fail-closed). Karyawan di luar visibilitas = 404 (bukan 403).
"Bawahan langsung" = `employee.supervisorid` (struktur yang ada; `workunit.parentid` tidak dipakai).
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import Query

from app.modules.hr.errors import not_found
from app.shared.db import fetch_one

PiiTier = Annotated[
    str,
    Query(pattern=r"^(full|supervisor|self)$", description="Diisi BFF dari role session (default fail-closed)"),
]
ViewerUserId = Annotated[str, Query(max_length=50, description="User login pemanggil (diisi BFF dari session)")]

LEVEL_FULL = "full"        # HR penuh
LEVEL_OWNER = "owner"      # pemilik profil (boleh PII miliknya)
LEVEL_LIMITED = "limited"  # atasan melihat bawahan → PII sensitif di-mask

# Kolom yang DIHAPUS dari profil level `limited`.
SENSITIVE_FIELDS = frozenset({
    "basic_salary", "identity_type", "identity_number", "account_no",
    "personal_phone", "personal_email", "mobile_personal", "address_street", "address_kelurahan",
    "address_kecamatan", "address_city", "address_postal_code", "families",
    "has_signature", "has_initial_paraf", "birth_date", "birth_place",
    # Data pribadi spesifik/keluarga (UU PDP) — atasan tidak perlu melihatnya untuk bawahan.
    "religion", "marital", "dependent", "nonactive_description", "active_histories",
})


async def resolve_viewer_employee(viewer_user_id: str | None, conn: Any = None) -> str | None:
    login = (viewer_user_id or "").strip().upper()
    if not login:
        return None
    row = await fetch_one(
        "SELECT lc.employeeid AS employee_id FROM personalia.logincorporate lc "
        "WHERE upper(lc.login) = $1 LIMIT 1",
        login, conn=conn,
    )
    return row["employee_id"] if row else None


async def employee_level(
    employee_id: str,
    *,
    scope_branch: str | None,
    pii_tier: str,
    viewer_user_id: str | None,
    conn: Any = None,
    for_update: bool = False,
) -> str:
    """Level akses viewer terhadap `employee_id`; 404 bila tidak ada / di luar scope cabang / tak terlihat."""
    sql = (
        "SELECT e.employeeid AS employee_id, e.supervisorid AS supervisor_id "
        "FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid "
        "WHERE e.employeeid = $1"
    )
    params: list[Any] = [employee_id]
    if scope_branch:
        params.append(scope_branch)
        sql += f" AND i.branchcode = ${len(params)}"
    if for_update:
        sql += " FOR UPDATE OF e"
    row = await fetch_one(sql, *params, conn=conn)
    if not row:
        raise not_found("Karyawan tidak ditemukan.")
    if pii_tier == "full":
        return LEVEL_FULL
    viewer_emp = await resolve_viewer_employee(viewer_user_id, conn=conn)
    if viewer_emp is None:
        raise not_found("Karyawan tidak ditemukan.")
    if employee_id == viewer_emp:
        return LEVEL_OWNER
    if pii_tier == "supervisor" and row["supervisor_id"] == viewer_emp:
        return LEVEL_LIMITED
    raise not_found("Karyawan tidak ditemukan.")


async def visibility_clause(
    pii_tier: str, viewer_user_id: str | None, params: list[Any], employee_alias: str = "e", conn: Any = None
) -> str:
    """Fragmen `AND ...` untuk list/search; menambah parameter ke `params` (in-place). `alias` = konstanta kode."""
    if pii_tier == "full":
        return ""
    viewer_emp = await resolve_viewer_employee(viewer_user_id, conn=conn)
    if viewer_emp is None:
        return " AND FALSE"
    params.append(viewer_emp)
    n = len(params)
    if pii_tier == "supervisor":
        return f" AND ({employee_alias}.employeeid = ${n} OR {employee_alias}.supervisorid = ${n})"
    return f" AND {employee_alias}.employeeid = ${n}"


def mask_profile(profile: dict, level: str) -> dict:
    """Level `limited` → buang kolom sensitif; level lain tidak diubah."""
    if level != LEVEL_LIMITED:
        return profile
    return {k: v for k, v in profile.items() if k not in SENSITIVE_FIELDS}
