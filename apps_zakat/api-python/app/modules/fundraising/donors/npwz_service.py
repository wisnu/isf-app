"""Generate NPWZ donatur (parity `IndividualDonor/CorporateDonor.GenerateNPWZ`, diperbaiki).

Format: `{kode}.{seq:06d}.{sektor}.{KPP}.{PKPP}`
- individu : kode = `fieldofwork.fnpwzcode` dengan '0'→'B' ('04' → 'B4');
- korporat : kode = 'B2' bila corporation ∈ {C, F}, selain itu 'B1'.
Counter: `fund.custom_idgen ('DONOR.EconomicSector', sektor)` — `last_id + 1`, dalam transaksi
yang SAMA dengan UPDATE donor (legacy commit terpisah → nomor bocor bila gagal).
"""

from __future__ import annotations

import re

from app.modules.fundraising.donors.extras_common import ServiceError
from app.shared.actor import require_actor
from app.shared.db import get_pool

_ID_NAME = "DONOR.EconomicSector"
_INCOMPLETE_INDIVIDUAL = "Donor harus melengkapi data Bidang Pekerjaan, Bidang Usaha Dan NPWP"
_INCOMPLETE_CORPORATE = "Donor harus melengkapi data Bidang Usaha Dan NPWP"


def clean_npwp(npwp: str | None) -> str:
    """Hapus `.`, `-`, spasi. NULL → ''."""
    return re.sub(r"[.\-\s]", "", npwp or "")


def individual_prefix(fnpwz_code: str | None) -> str:
    """Kode pekerjaan → prefix NPWZ ('0'→'B'). Kosong/NULL → ''."""
    return (fnpwz_code or "").strip().replace("0", "B")


def corporate_prefix(corporation: str | None) -> str:
    return "B2" if (corporation or "").strip() in ("C", "F") else "B1"


def build_npwz(prefix: str, seq: int, sector: str, npwp: str | None) -> str:
    """Rakit NPWZ. Prasyarat (prefix/sector/npwp ≥ 6 digit) divalidasi pemanggil."""
    npwp_clean = clean_npwp(npwp)
    return f"{prefix}.{seq:06d}.{sector}.{npwp_clean[-6:-3]}.{npwp_clean[-3:]}"


async def generate_npwz(
    donor_id: int,
    *,
    donor_type: str,  # 'individual' | 'corporate'
    force: bool,
    scope_branch: str | None,
    actor_id: str | None,
) -> dict:
    """Generate NPWZ satu donor. Error → `ServiceError` (404/409/422)."""
    actor = require_actor(actor_id, "user_id")
    is_corp = donor_type == "corporate"
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            params: list = [donor_id]
            branch_sql = ""
            if scope_branch:
                params.append(scope_branch)
                branch_sql = "AND TRIM(d.branchcode) = $2"
            if is_corp:
                sql = f"""
                    SELECT d.donorid, d.donorno, d.npwp, d.npwz, d.economicsector,
                           cd.corporation AS corporation, NULL AS fnpwzcode, NULL AS fworkid
                    FROM fund.donor d
                    JOIN fund.corporatedonor cd ON cd.donorid = d.donorid
                    WHERE d.donorid = $1 {branch_sql}
                    FOR UPDATE OF d
                """
            else:
                sql = f"""
                    SELECT d.donorid, d.donorno, d.npwp, d.npwz, d.economicsector,
                           NULL AS corporation, fw.fnpwzcode AS fnpwzcode, idn.fworkid AS fworkid
                    FROM fund.donor d
                    JOIN fund.individualdonor idn ON idn.donorid = d.donorid
                    LEFT JOIN fund.fieldofwork fw ON fw.fworkid = idn.fworkid
                    WHERE d.donorid = $1 {branch_sql}
                    FOR UPDATE OF d
                """
            row = await conn.fetchrow(sql, *params)
            if not row:
                raise ServiceError(404, "NOT_FOUND", "Donatur tidak ditemukan")

            sector = (row["economicsector"] or "").strip()
            npwp_clean = clean_npwp(row["npwp"])
            if not sector or not npwp_clean or (not is_corp and not row["fworkid"]):
                raise ServiceError(
                    422, "VALIDATION_ERROR",
                    _INCOMPLETE_CORPORATE if is_corp else _INCOMPLETE_INDIVIDUAL,
                )
            if len(npwp_clean) < 6:
                raise ServiceError(422, "VALIDATION_ERROR", "NPWP tidak valid (minimal 6 digit)")

            if is_corp:
                prefix = corporate_prefix(row["corporation"])
            else:
                prefix = individual_prefix(row["fnpwzcode"])
                if not prefix:
                    raise ServiceError(
                        422, "VALIDATION_ERROR",
                        "Kode NPWZ Bidang Pekerjaan donor belum diisi (lengkapi di master Bidang Pekerjaan)",
                    )

            old_npwz = (row["npwz"] or "").strip() or None
            if old_npwz and not force:
                raise ServiceError(409, "NPWZ_EXISTS", "Donor sudah memiliki NPWZ")

            # Counter atomik (FOR UPDATE) — naik hanya bila seluruh validasi lolos.
            counter = await conn.fetchrow(
                "SELECT last_id FROM fund.custom_idgen WHERE idname = $1 AND idcode = $2 FOR UPDATE",
                _ID_NAME, sector,
            )
            if counter:
                seq = int(counter["last_id"] or 0) + 1
                await conn.execute(
                    "UPDATE fund.custom_idgen SET last_id = $1 WHERE idname = $2 AND idcode = $3",
                    seq, _ID_NAME, sector,
                )
            else:
                seq = 1
                await conn.execute(
                    "INSERT INTO fund.custom_idgen(idname, idcode, last_id, locked) VALUES($1,$2,$3,'F')",
                    _ID_NAME, sector, seq,
                )

            npwz = build_npwz(prefix, seq, sector, row["npwp"])
            dup = await conn.fetchval(
                "SELECT 1 FROM fund.donor WHERE npwz = $1 AND donorid <> $2 LIMIT 1", npwz, donor_id,
            )
            if dup:
                # Rollback seluruh transaksi (counter tidak ikut naik).
                raise ServiceError(409, "NPWZ_DUPLICATE", "NPWZ yang dihasilkan sudah dipakai donor lain")
            await conn.execute("UPDATE fund.donor SET npwz = $1 WHERE donorid = $2", npwz, donor_id)
    return {
        "donor_id": int(row["donorid"]),
        "donor_no": row["donorno"],
        "npwz": npwz,
        "previous_npwz": old_npwz,
        "actor": actor.upper(),
    }
