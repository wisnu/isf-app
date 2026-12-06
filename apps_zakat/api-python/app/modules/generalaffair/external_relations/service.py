from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.modules.generalaffair.external_relations.schema import (
    ContactBody,
    ExternalContactListResponse,
    ExternalContactRow,
    ExternalOrgBody,
    ExternalOrgDetail,
    ExternalOrgListResponse,
    ExternalOrgRow,
    Pagination,
    RegionAreaBody,
    RegionAreaDetail,
    RegionAreaListResponse,
    RegionAreaRow,
    RepresentativeListResponse,
    RepresentativeRow,
)
from app.shared.db import fetch_all, fetch_one, transaction

LOCK_REGION_AREA = 8_002_001
LOCK_REGION_REP = 8_002_002
LOCK_EXTERNAL_ORG = 8_002_003
LOCK_EXTERNAL_CONTACT = 8_002_004
LOCK_INDIVIDU = 8_002_005

_INDIVIDU_SELECT = (
    "i.individuid AS individu_id, "
    "COALESCE(i.individuname, '') AS name, "
    "i.addressstreet AS address_street, "
    "i.addresskecamatan AS address_kecamatan, "
    "i.addresskelurahan AS address_kelurahan, "
    "i.addresscity AS address_city, "
    "i.phonenumber AS phone_number"
)


@dataclass(frozen=True)
class _OrgConfig:
    org_type: str
    contact_type: str
    org_contact_type: str
    label: str
    contact_label: str


ISLAMIC_ORG = _OrgConfig(
    org_type="I",
    contact_type="O",
    org_contact_type="I",
    label="Organisasi",
    contact_label="kontak",
)

NEWS_AGENCY = _OrgConfig(
    org_type="N",
    contact_type="O",
    org_contact_type="J",
    label="Kantor berita",
    contact_label="wartawan",
)


class ExternalRelationsError(Exception):
    """Error bisnis Hubungan Eksternal; dipetakan ke status & kode JSON standar."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def not_found(message: str) -> ExternalRelationsError:
    return ExternalRelationsError(404, "NOT_FOUND", message)


def duplicate(code: str, message: str) -> ExternalRelationsError:
    return ExternalRelationsError(409, code, message)


def in_use(message: str) -> ExternalRelationsError:
    return ExternalRelationsError(409, "IN_USE", message)


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _total_pages(total: int, page_size: int) -> int:
    return (total + page_size - 1) // page_size if total else 0


async def _next_seq_id(
    conn: Any,
    *,
    lock_key: int,
    seq_name: str,
    table: str,
    pk_col: str,
) -> int:
    """Alokasi PK baru dari sequence `personalia.seq_*` dengan sinkronisasi aman."""
    await conn.execute("SELECT pg_advisory_xact_lock($1)", lock_key)
    max_id = int(await conn.fetchval(f"SELECT COALESCE(MAX({pk_col}), 0) FROM {table}") or 0)
    next_val = int(await conn.fetchval(f"SELECT nextval('{seq_name}')"))
    if next_val <= max_id:
        next_val = max_id + 1
        await conn.fetchval(f"SELECT setval('{seq_name}', $1, true)", next_val)
    return next_val


async def _cleanup_individu_if_unused(conn: Any, individu_id: int | None) -> bool:
    """Hapus `personalia.individu` hanya jika tidak direferensikan employee/kontak lain."""
    if individu_id is None:
        return False
    await conn.execute("SELECT pg_advisory_xact_lock($1)", LOCK_INDIVIDU)
    row = await conn.fetchrow(
        "SELECT individuid FROM personalia.individu WHERE individuid = $1 FOR UPDATE",
        individu_id,
    )
    if not row:
        return False

    used_emp = await conn.fetchrow(
        "SELECT 1 AS used FROM personalia.employee WHERE individuid = $1 LIMIT 1",
        individu_id,
    )
    if used_emp:
        return False

    used_rep = await conn.fetchrow(
        "SELECT 1 AS used FROM personalia.regionrepresentation WHERE individuid = $1 LIMIT 1",
        individu_id,
    )
    if used_rep:
        return False

    used_ext = await conn.fetchrow(
        "SELECT 1 AS used FROM personalia.externalcontact WHERE individuid = $1 LIMIT 1",
        individu_id,
    )
    if used_ext:
        return False

    await conn.execute("DELETE FROM personalia.individu WHERE individuid = $1", individu_id)
    return True


# ── Regions & Representatives ─────────────────────────────────────────────────


async def list_regions(
    search: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> RegionAreaListResponse:
    page = max(1, page)
    page_size = max(1, min(200, page_size))
    where = ""
    params: list[Any] = []
    if search and search.strip():
        params.append(f"%{_escape_like(search.strip())}%")
        where = (
            "WHERE (COALESCE(r.regionareacode, '') ILIKE $1 ESCAPE '\\' "
            "OR COALESCE(r.regionareaname, '') ILIKE $1 ESCAPE '\\')"
        )

    count_row = await fetch_one(
        f"SELECT CAST(COUNT(*) AS INTEGER) AS c FROM personalia.regionarea r {where}",
        *params,
    )
    total = int((count_row or {}).get("c", 0))
    lp, op = len(params) + 1, len(params) + 2
    rows = await fetch_all(
        f"""
        SELECT
            r.regionareaid AS region_area_id,
            COALESCE(r.regionareacode, '') AS region_area_code,
            COALESCE(r.regionareaname, '') AS region_area_name,
            CAST(COUNT(rr.regionrepresentionid) AS INTEGER) AS representative_count
        FROM personalia.regionarea r
        LEFT JOIN personalia.regionrepresentation rr ON rr.regionareaid = r.regionareaid
        {where}
        GROUP BY r.regionareaid, r.regionareacode, r.regionareaname
        ORDER BY r.regionareacode, r.regionareaid
        LIMIT ${lp} OFFSET ${op}
        """,
        *params,
        page_size,
        (page - 1) * page_size,
    )
    return RegionAreaListResponse(
        rows=[RegionAreaRow(**r) for r in rows],
        pagination=Pagination(
            page=page,
            page_size=page_size,
            total=total,
            total_pages=_total_pages(total, page_size),
        ),
    )


async def get_region_detail(region_id: int) -> RegionAreaDetail:
    region = await fetch_one(
        """
        SELECT
            regionareaid AS region_area_id,
            COALESCE(regionareacode, '') AS region_area_code,
            COALESCE(regionareaname, '') AS region_area_name
        FROM personalia.regionarea
        WHERE regionareaid = $1
        """,
        region_id,
    )
    if not region:
        raise not_found("Wilayah tidak ditemukan")

    reps = await fetch_all(
        f"""
        SELECT
            rr.regionrepresentionid AS region_representation_id,
            {_INDIVIDU_SELECT}
        FROM personalia.regionrepresentation rr
        JOIN personalia.individu i ON i.individuid = rr.individuid
        WHERE rr.regionareaid = $1
        ORDER BY rr.regionrepresentionid
        """,
        region_id,
    )
    return RegionAreaDetail(
        region_area_id=region["region_area_id"],
        region_area_code=region["region_area_code"],
        region_area_name=region["region_area_name"],
        representatives=[RepresentativeRow(**r) for r in reps],
    )


async def _assert_region_unique(
    conn: Any,
    code: str,
    name: str,
    exclude_id: int | None,
) -> None:
    dup_code = await fetch_one(
        """
        SELECT regionareaid
        FROM personalia.regionarea
        WHERE LOWER(TRIM(COALESCE(regionareacode, ''))) = LOWER($1)
          AND regionareaid <> COALESCE($2, -1)
        LIMIT 1
        """,
        code,
        exclude_id,
        conn=conn,
    )
    if dup_code:
        raise duplicate("DUPLICATE_CODE", f'Kode wilayah "{code}" sudah digunakan')

    dup_name = await fetch_one(
        """
        SELECT regionareaid
        FROM personalia.regionarea
        WHERE LOWER(TRIM(COALESCE(regionareaname, ''))) = LOWER($1)
          AND regionareaid <> COALESCE($2, -1)
        LIMIT 1
        """,
        name,
        exclude_id,
        conn=conn,
    )
    if dup_name:
        raise duplicate("DUPLICATE_NAME", f'Nama wilayah "{name}" sudah digunakan')


async def create_region(body: RegionAreaBody) -> dict[str, Any]:
    async with transaction() as conn:
        new_id = await _next_seq_id(
            conn,
            lock_key=LOCK_REGION_AREA,
            seq_name="personalia.seq_regionarea",
            table="personalia.regionarea",
            pk_col="regionareaid",
        )
        await _assert_region_unique(conn, body.region_area_code, body.region_area_name, None)
        await conn.execute(
            """
            INSERT INTO personalia.regionarea (regionareaid, regionareacode, regionareaname)
            VALUES ($1, $2, $3)
            """,
            new_id,
            body.region_area_code,
            body.region_area_name,
        )
    return {
        "region_area_id": new_id,
        "region_area_code": body.region_area_code,
        "region_area_name": body.region_area_name,
    }


async def update_region(region_id: int, body: RegionAreaBody) -> dict[str, Any]:
    async with transaction() as conn:
        await conn.execute("SELECT pg_advisory_xact_lock($1)", LOCK_REGION_AREA)
        existing = await fetch_one(
            "SELECT regionareaid FROM personalia.regionarea WHERE regionareaid = $1",
            region_id,
            conn=conn,
        )
        if not existing:
            raise not_found("Wilayah tidak ditemukan")
        await _assert_region_unique(conn, body.region_area_code, body.region_area_name, region_id)
        await conn.execute(
            """
            UPDATE personalia.regionarea
            SET regionareacode = $1, regionareaname = $2
            WHERE regionareaid = $3
            """,
            body.region_area_code,
            body.region_area_name,
            region_id,
        )
    return {
        "region_area_id": region_id,
        "region_area_code": body.region_area_code,
        "region_area_name": body.region_area_name,
    }


async def delete_region(region_id: int) -> dict[str, bool]:
    async with transaction() as conn:
        await conn.execute("SELECT pg_advisory_xact_lock($1)", LOCK_REGION_AREA)
        existing = await fetch_one(
            "SELECT regionareaid FROM personalia.regionarea WHERE regionareaid = $1",
            region_id,
            conn=conn,
        )
        if not existing:
            raise not_found("Wilayah tidak ditemukan")
        used = await fetch_one(
            "SELECT 1 AS x FROM personalia.regionrepresentation WHERE regionareaid = $1 LIMIT 1",
            region_id,
            conn=conn,
        )
        if used:
            raise in_use("Wilayah tidak dapat dihapus karena masih memiliki perwakilan")
        await conn.execute("DELETE FROM personalia.regionarea WHERE regionareaid = $1", region_id)
    return {"deleted": True}


async def list_representatives(
    region_id: int,
    search: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> RepresentativeListResponse:
    page = max(1, page)
    page_size = max(1, min(200, page_size))

    region = await fetch_one(
        """
        SELECT
            r.regionareaid AS region_area_id,
            COALESCE(r.regionareacode, '') AS region_area_code,
            COALESCE(r.regionareaname, '') AS region_area_name,
            CAST(COUNT(rr.regionrepresentionid) AS INTEGER) AS representative_count
        FROM personalia.regionarea r
        LEFT JOIN personalia.regionrepresentation rr ON rr.regionareaid = r.regionareaid
        WHERE r.regionareaid = $1
        GROUP BY r.regionareaid, r.regionareacode, r.regionareaname
        """,
        region_id,
    )
    if not region:
        raise not_found("Wilayah tidak ditemukan")

    params: list[Any] = [region_id]
    search_sql = ""
    if search and search.strip():
        params.append(f"%{_escape_like(search.strip())}%")
        search_sql = (
            "AND (COALESCE(i.individuname, '') ILIKE $2 ESCAPE '\\' "
            "OR COALESCE(i.addressstreet, '') ILIKE $2 ESCAPE '\\' "
            "OR COALESCE(i.addresscity, '') ILIKE $2 ESCAPE '\\' "
            "OR COALESCE(i.phonenumber, '') ILIKE $2 ESCAPE '\\')"
        )

    count_row = await fetch_one(
        f"""
        SELECT CAST(COUNT(*) AS INTEGER) AS c
        FROM personalia.regionrepresentation rr
        JOIN personalia.individu i ON i.individuid = rr.individuid
        WHERE rr.regionareaid = $1 {search_sql}
        """,
        *params,
    )
    total = int((count_row or {}).get("c", 0))
    lp, op = len(params) + 1, len(params) + 2
    rows = await fetch_all(
        f"""
        SELECT
            rr.regionrepresentionid AS region_representation_id,
            {_INDIVIDU_SELECT}
        FROM personalia.regionrepresentation rr
        JOIN personalia.individu i ON i.individuid = rr.individuid
        WHERE rr.regionareaid = $1 {search_sql}
        ORDER BY rr.regionrepresentionid
        LIMIT ${lp} OFFSET ${op}
        """,
        *params,
        page_size,
        (page - 1) * page_size,
    )
    return RepresentativeListResponse(
        region=RegionAreaRow(**region),
        rows=[RepresentativeRow(**r) for r in rows],
        pagination=Pagination(
            page=page,
            page_size=page_size,
            total=total,
            total_pages=_total_pages(total, page_size),
        ),
    )


async def create_representative(region_id: int, body: ContactBody) -> dict[str, Any]:
    async with transaction() as conn:
        region = await fetch_one(
            "SELECT regionareaid FROM personalia.regionarea WHERE regionareaid = $1",
            region_id,
            conn=conn,
        )
        if not region:
            raise not_found("Wilayah tidak ditemukan")

        individu_id = await _next_seq_id(
            conn,
            lock_key=LOCK_INDIVIDU,
            seq_name="personalia.seq_individu",
            table="personalia.individu",
            pk_col="individuid",
        )
        await conn.execute(
            """
            INSERT INTO personalia.individu (
                individuid, individuname, addressstreet, addresskecamatan,
                addresskelurahan, addresscity, phonenumber, branchcode
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
            """,
            individu_id,
            body.name,
            body.address_street,
            body.address_kecamatan,
            body.address_kelurahan,
            body.address_city,
            body.phone_number,
            body.branch_code,
        )

        rep_id = await _next_seq_id(
            conn,
            lock_key=LOCK_REGION_REP,
            seq_name="personalia.seq_regionrepresentation",
            table="personalia.regionrepresentation",
            pk_col="regionrepresentionid",
        )
        await conn.execute(
            """
            INSERT INTO personalia.regionrepresentation (
                regionrepresentionid, individuid, regionareaid
            )
            VALUES ($1, $2, $3)
            """,
            rep_id,
            individu_id,
            region_id,
        )

    return {
        "region_representation_id": rep_id,
        "region_area_id": region_id,
        "individu_id": individu_id,
        "name": body.name,
        "address_street": body.address_street,
        "address_kecamatan": body.address_kecamatan,
        "address_kelurahan": body.address_kelurahan,
        "address_city": body.address_city,
        "phone_number": body.phone_number,
    }


async def update_representative(
    region_id: int,
    rep_id: int,
    body: ContactBody,
) -> dict[str, Any]:
    async with transaction() as conn:
        row = await fetch_one(
            """
            SELECT rr.regionrepresentionid, rr.individuid
            FROM personalia.regionrepresentation rr
            WHERE rr.regionrepresentionid = $1 AND rr.regionareaid = $2
            """,
            rep_id,
            region_id,
            conn=conn,
        )
        if not row:
            raise not_found("Perwakilan wilayah tidak ditemukan")

        individu_id = row["individuid"]
        await conn.execute(
            """
            UPDATE personalia.individu
            SET individuname = $1,
                addressstreet = $2,
                addresskecamatan = $3,
                addresskelurahan = $4,
                addresscity = $5,
                phonenumber = $6
            WHERE individuid = $7
            """,
            body.name,
            body.address_street,
            body.address_kecamatan,
            body.address_kelurahan,
            body.address_city,
            body.phone_number,
            individu_id,
        )

    return {
        "region_representation_id": rep_id,
        "region_area_id": region_id,
        "individu_id": individu_id,
        "name": body.name,
        "address_street": body.address_street,
        "address_kecamatan": body.address_kecamatan,
        "address_kelurahan": body.address_kelurahan,
        "address_city": body.address_city,
        "phone_number": body.phone_number,
    }


async def delete_representative(region_id: int, rep_id: int) -> dict[str, Any]:
    async with transaction() as conn:
        deleted = await conn.fetchrow(
            """
            DELETE FROM personalia.regionrepresentation
            WHERE regionrepresentionid = $1 AND regionareaid = $2
            RETURNING individuid
            """,
            rep_id,
            region_id,
        )
        if not deleted:
            raise not_found("Perwakilan wilayah tidak ditemukan")
        individu_deleted = await _cleanup_individu_if_unused(conn, deleted["individuid"])
    return {"deleted": True, "individu_deleted": individu_deleted}


# ── External Organizations & Contacts (STI: 'I' vs 'N') ───────────────────────


async def list_external_orgs(
    cfg: _OrgConfig,
    search: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> ExternalOrgListResponse:
    page = max(1, page)
    page_size = max(1, min(200, page_size))

    params: list[Any] = [cfg.org_type, cfg.contact_type, cfg.org_contact_type]
    search_sql = ""
    if search and search.strip():
        params.append(f"%{_escape_like(search.strip())}%")
        search_sql = (
            "AND (COALESCE(o.extorgcode, '') ILIKE $4 ESCAPE '\\' "
            "OR COALESCE(o.extorgname, '') ILIKE $4 ESCAPE '\\' "
            "OR COALESCE(o.extorgcity, '') ILIKE $4 ESCAPE '\\' "
            "OR COALESCE(o.extorgaddress, '') ILIKE $4 ESCAPE '\\' "
            "OR COALESCE(o.extorgdescription, '') ILIKE $4 ESCAPE '\\')"
        )

    count_params: list[Any] = [cfg.org_type]
    count_search = ""
    if search and search.strip():
        count_params.append(f"%{_escape_like(search.strip())}%")
        count_search = (
            "AND (COALESCE(o.extorgcode, '') ILIKE $2 ESCAPE '\\' "
            "OR COALESCE(o.extorgname, '') ILIKE $2 ESCAPE '\\' "
            "OR COALESCE(o.extorgcity, '') ILIKE $2 ESCAPE '\\' "
            "OR COALESCE(o.extorgaddress, '') ILIKE $2 ESCAPE '\\' "
            "OR COALESCE(o.extorgdescription, '') ILIKE $2 ESCAPE '\\')"
        )

    count_row = await fetch_one(
        f"""
        SELECT CAST(COUNT(*) AS INTEGER) AS c
        FROM personalia.externalorganization o
        WHERE o.extorgtype = $1 {count_search}
        """,
        *count_params,
    )
    total = int((count_row or {}).get("c", 0))
    lp, op = len(params) + 1, len(params) + 2

    rows = await fetch_all(
        f"""
        SELECT
            o.extorgid AS ext_org_id,
            o.extorgcode AS code,
            COALESCE(o.extorgname, '') AS name,
            o.extorgaddress AS address,
            o.extorgcity AS city,
            o.extorgdescription AS description,
            CAST(COUNT(c.extcontactid) AS INTEGER) AS contact_count
        FROM personalia.externalorganization o
        LEFT JOIN personalia.externalcontact c
            ON c.extorgid = o.extorgid
           AND c.extcontacttype = $2
           AND c.extorgcontacttype = $3
        WHERE o.extorgtype = $1 {search_sql}
        GROUP BY o.extorgid, o.extorgcode, o.extorgname, o.extorgaddress, o.extorgcity, o.extorgdescription
        ORDER BY o.extorgname, o.extorgid
        LIMIT ${lp} OFFSET ${op}
        """,
        *params,
        page_size,
        (page - 1) * page_size,
    )
    return ExternalOrgListResponse(
        rows=[ExternalOrgRow(**r) for r in rows],
        pagination=Pagination(
            page=page,
            page_size=page_size,
            total=total,
            total_pages=_total_pages(total, page_size),
        ),
    )


async def get_external_org_detail(cfg: _OrgConfig, org_id: int) -> ExternalOrgDetail:
    org = await fetch_one(
        """
        SELECT
            extorgid AS ext_org_id,
            extorgcode AS code,
            COALESCE(extorgname, '') AS name,
            extorgaddress AS address,
            extorgcity AS city,
            extorgdescription AS description
        FROM personalia.externalorganization
        WHERE extorgid = $1 AND extorgtype = $2
        """,
        org_id,
        cfg.org_type,
    )
    if not org:
        raise not_found(f"{cfg.label} tidak ditemukan")

    contacts = await fetch_all(
        f"""
        SELECT
            c.extcontactid AS ext_contact_id,
            {_INDIVIDU_SELECT}
        FROM personalia.externalcontact c
        JOIN personalia.individu i ON i.individuid = c.individuid
        WHERE c.extorgid = $1
          AND c.extcontacttype = $2
          AND c.extorgcontacttype = $3
        ORDER BY c.extcontactid
        """,
        org_id,
        cfg.contact_type,
        cfg.org_contact_type,
    )
    return ExternalOrgDetail(
        ext_org_id=org["ext_org_id"],
        code=org["code"],
        name=org["name"],
        address=org["address"],
        city=org["city"],
        description=org["description"],
        contacts=[ExternalContactRow(**c) for c in contacts],
    )


async def _assert_external_org_code_unique(
    conn: Any,
    cfg: _OrgConfig,
    code: str | None,
    exclude_id: int | None,
) -> None:
    if not code:
        return
    dup = await fetch_one(
        """
        SELECT extorgid
        FROM personalia.externalorganization
        WHERE extorgtype = $1
          AND extorgcode IS NOT NULL
          AND LOWER(TRIM(extorgcode)) = LOWER($2)
          AND extorgid <> COALESCE($3, -1)
        LIMIT 1
        """,
        cfg.org_type,
        code,
        exclude_id,
        conn=conn,
    )
    if dup:
        raise duplicate("DUPLICATE_CODE", f'Kode "{code}" sudah digunakan')


async def create_external_org(cfg: _OrgConfig, body: ExternalOrgBody) -> dict[str, Any]:
    async with transaction() as conn:
        new_id = await _next_seq_id(
            conn,
            lock_key=LOCK_EXTERNAL_ORG,
            seq_name="personalia.seq_externalorganization",
            table="personalia.externalorganization",
            pk_col="extorgid",
        )
        await _assert_external_org_code_unique(conn, cfg, body.code, None)
        await conn.execute(
            """
            INSERT INTO personalia.externalorganization (
                extorgid, extorgcode, extorgname, extorgaddress,
                extorgcity, extorgdescription, extorgtype
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            """,
            new_id,
            body.code,
            body.name,
            body.address,
            body.city,
            body.description,
            cfg.org_type,
        )
    return {
        "ext_org_id": new_id,
        "code": body.code,
        "name": body.name,
        "address": body.address,
        "city": body.city,
        "description": body.description,
    }


async def update_external_org(
    cfg: _OrgConfig,
    org_id: int,
    body: ExternalOrgBody,
) -> dict[str, Any]:
    async with transaction() as conn:
        await conn.execute("SELECT pg_advisory_xact_lock($1)", LOCK_EXTERNAL_ORG)
        existing = await fetch_one(
            "SELECT extorgid FROM personalia.externalorganization WHERE extorgid = $1 AND extorgtype = $2",
            org_id,
            cfg.org_type,
            conn=conn,
        )
        if not existing:
            raise not_found(f"{cfg.label} tidak ditemukan")
        await _assert_external_org_code_unique(conn, cfg, body.code, org_id)
        await conn.execute(
            """
            UPDATE personalia.externalorganization
            SET extorgcode = $1,
                extorgname = $2,
                extorgaddress = $3,
                extorgcity = $4,
                extorgdescription = $5
            WHERE extorgid = $6 AND extorgtype = $7
            """,
            body.code,
            body.name,
            body.address,
            body.city,
            body.description,
            org_id,
            cfg.org_type,
        )
    return {
        "ext_org_id": org_id,
        "code": body.code,
        "name": body.name,
        "address": body.address,
        "city": body.city,
        "description": body.description,
    }


async def delete_external_org(cfg: _OrgConfig, org_id: int) -> dict[str, bool]:
    async with transaction() as conn:
        await conn.execute("SELECT pg_advisory_xact_lock($1)", LOCK_EXTERNAL_ORG)
        existing = await fetch_one(
            "SELECT extorgid FROM personalia.externalorganization WHERE extorgid = $1 AND extorgtype = $2",
            org_id,
            cfg.org_type,
            conn=conn,
        )
        if not existing:
            raise not_found(f"{cfg.label} tidak ditemukan")
        used = await fetch_one(
            "SELECT 1 AS x FROM personalia.externalcontact WHERE extorgid = $1 LIMIT 1",
            org_id,
            conn=conn,
        )
        if used:
            raise in_use(f"{cfg.label} tidak dapat dihapus karena masih memiliki {cfg.contact_label}")
        await conn.execute(
            "DELETE FROM personalia.externalorganization WHERE extorgid = $1 AND extorgtype = $2",
            org_id,
            cfg.org_type,
        )
    return {"deleted": True}


async def list_external_contacts(
    cfg: _OrgConfig,
    org_id: int,
    search: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> ExternalContactListResponse:
    page = max(1, page)
    page_size = max(1, min(200, page_size))

    org = await fetch_one(
        """
        SELECT
            o.extorgid AS ext_org_id,
            o.extorgcode AS code,
            COALESCE(o.extorgname, '') AS name,
            o.extorgaddress AS address,
            o.extorgcity AS city,
            o.extorgdescription AS description,
            CAST(COUNT(c.extcontactid) AS INTEGER) AS contact_count
        FROM personalia.externalorganization o
        LEFT JOIN personalia.externalcontact c
            ON c.extorgid = o.extorgid
           AND c.extcontacttype = $3
           AND c.extorgcontacttype = $4
        WHERE o.extorgid = $1 AND o.extorgtype = $2
        GROUP BY o.extorgid, o.extorgcode, o.extorgname, o.extorgaddress, o.extorgcity, o.extorgdescription
        """,
        org_id,
        cfg.org_type,
        cfg.contact_type,
        cfg.org_contact_type,
    )
    if not org:
        raise not_found(f"{cfg.label} tidak ditemukan")

    params: list[Any] = [org_id, cfg.contact_type, cfg.org_contact_type]
    search_sql = ""
    if search and search.strip():
        params.append(f"%{_escape_like(search.strip())}%")
        search_sql = (
            "AND (COALESCE(i.individuname, '') ILIKE $4 ESCAPE '\\' "
            "OR COALESCE(i.addressstreet, '') ILIKE $4 ESCAPE '\\' "
            "OR COALESCE(i.addresscity, '') ILIKE $4 ESCAPE '\\' "
            "OR COALESCE(i.phonenumber, '') ILIKE $4 ESCAPE '\\')"
        )

    count_row = await fetch_one(
        f"""
        SELECT CAST(COUNT(*) AS INTEGER) AS c
        FROM personalia.externalcontact c
        JOIN personalia.individu i ON i.individuid = c.individuid
        WHERE c.extorgid = $1
          AND c.extcontacttype = $2
          AND c.extorgcontacttype = $3
          {search_sql}
        """,
        *params,
    )
    total = int((count_row or {}).get("c", 0))
    lp, op = len(params) + 1, len(params) + 2
    rows = await fetch_all(
        f"""
        SELECT
            c.extcontactid AS ext_contact_id,
            {_INDIVIDU_SELECT}
        FROM personalia.externalcontact c
        JOIN personalia.individu i ON i.individuid = c.individuid
        WHERE c.extorgid = $1
          AND c.extcontacttype = $2
          AND c.extorgcontacttype = $3
          {search_sql}
        ORDER BY c.extcontactid
        LIMIT ${lp} OFFSET ${op}
        """,
        *params,
        page_size,
        (page - 1) * page_size,
    )
    return ExternalContactListResponse(
        organization=ExternalOrgRow(**org),
        rows=[ExternalContactRow(**r) for r in rows],
        pagination=Pagination(
            page=page,
            page_size=page_size,
            total=total,
            total_pages=_total_pages(total, page_size),
        ),
    )


async def create_external_contact(
    cfg: _OrgConfig,
    org_id: int,
    body: ContactBody,
) -> dict[str, Any]:
    async with transaction() as conn:
        org = await fetch_one(
            "SELECT extorgid FROM personalia.externalorganization WHERE extorgid = $1 AND extorgtype = $2",
            org_id,
            cfg.org_type,
            conn=conn,
        )
        if not org:
            raise not_found(f"{cfg.label} tidak ditemukan")

        individu_id = await _next_seq_id(
            conn,
            lock_key=LOCK_INDIVIDU,
            seq_name="personalia.seq_individu",
            table="personalia.individu",
            pk_col="individuid",
        )
        await conn.execute(
            """
            INSERT INTO personalia.individu (
                individuid, individuname, addressstreet, addresskecamatan,
                addresskelurahan, addresscity, phonenumber, branchcode
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
            """,
            individu_id,
            body.name,
            body.address_street,
            body.address_kecamatan,
            body.address_kelurahan,
            body.address_city,
            body.phone_number,
            body.branch_code,
        )

        contact_id = await _next_seq_id(
            conn,
            lock_key=LOCK_EXTERNAL_CONTACT,
            seq_name="personalia.seq_externalcontact",
            table="personalia.externalcontact",
            pk_col="extcontactid",
        )
        await conn.execute(
            """
            INSERT INTO personalia.externalcontact (
                extcontactid, individuid, extcontacttype, extorgid, extorgcontacttype
            )
            VALUES ($1, $2, $3, $4, $5)
            """,
            contact_id,
            individu_id,
            cfg.contact_type,
            org_id,
            cfg.org_contact_type,
        )

    return {
        "ext_contact_id": contact_id,
        "ext_org_id": org_id,
        "individu_id": individu_id,
        "name": body.name,
        "address_street": body.address_street,
        "address_kecamatan": body.address_kecamatan,
        "address_kelurahan": body.address_kelurahan,
        "address_city": body.address_city,
        "phone_number": body.phone_number,
    }


async def update_external_contact(
    cfg: _OrgConfig,
    org_id: int,
    contact_id: int,
    body: ContactBody,
) -> dict[str, Any]:
    async with transaction() as conn:
        row = await fetch_one(
            """
            SELECT c.extcontactid, c.individuid
            FROM personalia.externalcontact c
            JOIN personalia.externalorganization o ON o.extorgid = c.extorgid
            WHERE c.extcontactid = $1
              AND c.extorgid = $2
              AND c.extcontacttype = $3
              AND c.extorgcontacttype = $4
              AND o.extorgtype = $5
            """,
            contact_id,
            org_id,
            cfg.contact_type,
            cfg.org_contact_type,
            cfg.org_type,
            conn=conn,
        )
        if not row:
            raise not_found(f"{cfg.contact_label.capitalize()} tidak ditemukan")

        individu_id = row["individuid"]
        await conn.execute(
            """
            UPDATE personalia.individu
            SET individuname = $1,
                addressstreet = $2,
                addresskecamatan = $3,
                addresskelurahan = $4,
                addresscity = $5,
                phonenumber = $6
            WHERE individuid = $7
            """,
            body.name,
            body.address_street,
            body.address_kecamatan,
            body.address_kelurahan,
            body.address_city,
            body.phone_number,
            individu_id,
        )

    return {
        "ext_contact_id": contact_id,
        "ext_org_id": org_id,
        "individu_id": individu_id,
        "name": body.name,
        "address_street": body.address_street,
        "address_kecamatan": body.address_kecamatan,
        "address_kelurahan": body.address_kelurahan,
        "address_city": body.address_city,
        "phone_number": body.phone_number,
    }


async def delete_external_contact(
    cfg: _OrgConfig,
    org_id: int,
    contact_id: int,
) -> dict[str, Any]:
    async with transaction() as conn:
        deleted = await conn.fetchrow(
            """
            DELETE FROM personalia.externalcontact
            WHERE extcontactid = $1
              AND extorgid = $2
              AND extcontacttype = $3
              AND extorgcontacttype = $4
              AND EXISTS (
                  SELECT 1 FROM personalia.externalorganization
                  WHERE extorgid = $2 AND extorgtype = $5
              )
            RETURNING individuid
            """,
            contact_id,
            org_id,
            cfg.contact_type,
            cfg.org_contact_type,
            cfg.org_type,
        )
        if not deleted:
            raise not_found(f"{cfg.contact_label.capitalize()} tidak ditemukan")
        individu_deleted = await _cleanup_individu_if_unused(conn, deleted["individuid"])
    return {"deleted": True, "individu_deleted": individu_deleted}
