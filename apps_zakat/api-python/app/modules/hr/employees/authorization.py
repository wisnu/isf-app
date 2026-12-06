"""Otorisasi `hr_employee` — tambah/ubah karyawan via save-and-submit (D1, ADR-0003).

Alur: BFF → `save_and_submit(entity_type='hr_employee', payload={action: create|edit, ...})`
  1. `employee_submit_guard` (core memanggilnya SEBELUM payload dipersist): validasi lengkap di server,
     hold guard (satu submission PENDING/PROCESSING per NIP, advisory lock), lalu MENGGANTI isi
     `payload` dengan payload kanonik (kolom klien/meta dibuang; kolom terkunci edit dibuang).
  2. Approver SPVGA (menu `hr.approval.employee`, maker != checker ditegakkan core `start_approve`)
     → `dispatch_employee` MENGHITUNG ULANG validasi lalu menulis dalam SATU transaksi.

Tanpa `ENTITY_TRANSACTION_CODE` → tidak pernah bypass limit (selalu PENDING).
Foto TIDAK ikut payload (dikelola endpoint `/photos`), sehingga approval edit tak menimpa foto.
Tidak ada logger yang mencetak nilai data karyawan (PII).
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date, datetime, time
from typing import Any, AsyncIterator

from fastapi import HTTPException

from app.modules.hr.ids import next_id
from app.modules.hr.employees.schema import (
    CHILD_KEYS,
    CREATE_REQUIRED,
    LOCKED_ON_EDIT,
    MAX_CHILDREN,
    REQUIRED_NOT_NULL,
    SCALAR_KEYS,
    parse_payload,
)
from app.shared.db import execute, fetch_all, fetch_one, transaction
from app.shared.errors import safe_error

ENTITY_EMPLOYEE = "hr_employee"
HOLD_STATUSES = ("PENDING", "PROCESSING")

_INDIVIDU_COLS: dict[str, str] = {
    "full_name": "individuname", "initial_name": "initialname", "gender": "gender",
    "birth_place": "birthplace", "birth_date": "birthdate", "identity_type": "identitytype",
    "identity_number": "identitynumber", "dependent": "dependent", "personal_phone": "phonenumber",
    "mobile_personal": "mobilenumberpersonal", "mobile_corporate": "mobilenumbercorporate",
    "personal_email": "emailpersonal", "corporate_email": "emailcorporate",
    "formal_education": "formaleducation", "marital": "marital", "religion": "religion",
    "address_street": "addressstreet", "address_kelurahan": "addresskelurahan",
    "address_kecamatan": "addresskecamatan", "address_city": "addresscity",
    "address_postal_code": "addresspostalcode", "account_no": "accountno",
}
_EMPLOYEE_COLS: dict[str, str] = {
    "supervisor_id": "supervisorid", "employment_status": "employeestatus",
    "entry_date": "employeeentrydate", "basic_salary": "basicsalary", "attendance_id": "attendanceid",
}
_DATE_KEYS = frozenset({"birth_date", "entry_date"})

# kind → (tabel induk, kolom PK, filter diskriminator konstan) untuk pemeriksaan kepemilikan child.
_OWNED_IDS_SQL: dict[str, str] = {
    "families": "SELECT familyid AS id FROM personalia.family WHERE individuid = $1",
    "formal_educations": (
        "SELECT educationid AS id FROM personalia.education WHERE individuid = $1 AND educationtype = 'F'"
    ),
    "nonformal_educations": (
        "SELECT educationid AS id FROM personalia.education WHERE individuid = $1 AND educationtype = 'N'"
    ),
    "work_experiences": "SELECT workexperienceid AS id FROM personalia.workexperience WHERE individuid = $1",
    "organization_experiences": (
        "SELECT organizationexperienceid AS id FROM personalia.organizationexperience WHERE individuid = $1"
    ),
    "training_seminars": (
        "SELECT trainingid AS id FROM personalia.training WHERE individuid = $1 AND trainingtype = 'S'"
    ),
}


class EmployeeValidationError(ValueError):
    """Pesan aman untuk user (lolos `safe_error`); membawa status HTTP & kode."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code


class EmployeeGuardError(HTTPException):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(status, message)
        self.code = code


def _bad(message: str) -> EmployeeValidationError:
    return EmployeeValidationError(422, "VALIDATION_ERROR", message)


def lock_key(employee_id: str) -> str:
    return f"hr_employee:{(employee_id or '').strip().upper()}"


def _dt(iso: str | None) -> datetime | None:
    return datetime.combine(date.fromisoformat(iso), time.min) if iso else None


# ── Kanonikalisasi (murni, tanpa DB) ──────────────────────────────────────────

def canonicalize(payload: dict, branch_code: str) -> dict:
    """Payload klien → payload kanonik. Gagal → ValueError (pesan aman)."""
    branch = (branch_code or "").strip().upper()
    if not branch or len(branch) > 5:
        raise ValueError("branch_code tidak valid")
    p = parse_payload(payload)
    action, given = p.action, p.model_fields_set
    canon: dict[str, Any] = {"action": action, "employee_id": p.employee_id}
    for key in SCALAR_KEYS:
        if action == "edit" and key in LOCKED_ON_EDIT:
            continue  # rank/penempatan diubah lewat endpoint tulis langsung, bukan edit profil
        value = getattr(p, key)
        if action == "create":
            if value is not None:
                canon[key] = value.isoformat() if isinstance(value, date) else value
        elif key in given:
            if value is None and key in REQUIRED_NOT_NULL:
                raise ValueError(f"{key} tidak boleh dikosongkan")
            canon[key] = value.isoformat() if isinstance(value, date) else value
    if action == "create":
        missing = [k for k in CREATE_REQUIRED if canon.get(k) is None]
        if missing:
            raise ValueError("Field wajib belum diisi: " + ", ".join(missing))
    if canon.get("supervisor_id") == p.employee_id:
        raise ValueError("Atasan langsung tidak boleh diri sendiri")
    for key in CHILD_KEYS:
        items = getattr(p, key)
        if items is None:
            continue
        if len(items) > MAX_CHILDREN[key]:
            raise ValueError(f"{key}: maksimal {MAX_CHILDREN[key]} baris")
        rows = [it.model_dump(mode="json") for it in items]
        if action == "create":
            for r in rows:
                r.pop("id", None)
        else:
            for r in rows:
                if r.get("id") is None:
                    r.pop("id", None)
            ids = [r["id"] for r in rows if "id" in r]
            if len(ids) != len(set(ids)):
                raise ValueError(f"{key}: id baris ganda")
        canon[key] = rows
    return canon


# ── Validasi terhadap DB (dipakai guard & dispatcher) ─────────────────────────

async def _validate_db(conn: Any, canon: dict, branch_code: str) -> dict:
    """Validasi referensial + kunci baris. Return ctx (`employee_id` aktual, `individu_id`, `owned`)."""
    branch = branch_code.strip().upper()
    emp_id = canon["employee_id"]
    ctx: dict[str, Any] = {"employee_id": emp_id}
    if canon["action"] == "create":
        if await fetch_one(
            "SELECT 1 AS x FROM personalia.employee WHERE upper(employeeid) = $1 LIMIT 1", emp_id, conn=conn
        ):
            raise EmployeeValidationError(409, "DUPLICATE", "NIP sudah digunakan karyawan lain.")
        if not await fetch_one(
            "SELECT 1 AS x FROM personalia.workunitposition wup "
            "JOIN personalia.workunit w ON w.workunitid = wup.workunitid "
            "JOIN personalia.position p ON p.positionid = wup.positionid "
            "WHERE wup.workunitid = $1 AND wup.positionid = $2 AND w.status = 'A' AND p.status = 'A'",
            canon["work_unit_id"], canon["position_id"], conn=conn,
        ):
            raise _bad("Kombinasi bidang kerja & jabatan tidak valid atau tidak aktif.")
    else:
        row = await fetch_one(
            "SELECT e.employeeid AS employee_id, e.individuid AS individu_id, e.isactive AS is_active "
            "FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid "
            "WHERE upper(e.employeeid) = $1 AND i.branchcode = $2 FOR UPDATE OF e",
            emp_id, branch, conn=conn,
        )
        if not row:
            raise EmployeeValidationError(404, "NOT_FOUND", "Karyawan tidak ditemukan.")
        if row["is_active"] != "T":
            raise EmployeeValidationError(409, "EMPLOYEE_INACTIVE", "Karyawan non-aktif tidak dapat diubah.")
        ctx["employee_id"], ctx["individu_id"] = row["employee_id"], row["individu_id"]
    if canon.get("attendance_id"):
        if await fetch_one(
            "SELECT 1 AS x FROM personalia.employee WHERE upper(attendanceid) = $1 "
            "AND upper(employeeid) <> $2 LIMIT 1",
            canon["attendance_id"], emp_id, conn=conn,
        ):
            raise EmployeeValidationError(409, "DUPLICATE", "Kode absensi sudah digunakan karyawan lain.")
    if canon.get("supervisor_id"):
        sup = await fetch_one(
            "SELECT s.employeeid AS employee_id FROM personalia.employee s "
            "JOIN personalia.individu si ON si.individuid = s.individuid "
            "WHERE upper(s.employeeid) = $1 AND s.isactive = 'T' AND si.branchcode = $2",
            canon["supervisor_id"], branch, conn=conn,
        )
        if not sup or sup["employee_id"].upper() == ctx["employee_id"].upper():
            raise _bad("Atasan langsung tidak valid (harus karyawan aktif di cabang yang sama).")
        canon["supervisor_id"] = sup["employee_id"]
    owned: dict[str, set[int]] = {}
    if canon["action"] == "edit":
        for kind in CHILD_KEYS:
            if kind not in canon:
                continue
            rows = await fetch_all(_OWNED_IDS_SQL[kind], ctx["individu_id"], conn=conn)
            owned[kind] = {int(r["id"]) for r in rows}
            for item in canon[kind]:
                if "id" in item and item["id"] not in owned[kind]:
                    raise _bad(f"{kind}: baris tidak ditemukan pada karyawan ini.")
    ctx["owned"] = owned
    return ctx


async def _pending_submission(conn: Any, employee_id: str, exclude_id: int | None) -> dict | None:
    sql = (
        "SELECT s.id FROM otorisasi.submission s WHERE s.entity_type = $1 "
        "AND s.status = ANY(CAST($2 AS TEXT[])) AND upper(s.payload->>'employee_id') = $3"
    )
    params: list[Any] = [ENTITY_EMPLOYEE, list(HOLD_STATUSES), employee_id.strip().upper()]
    if exclude_id is not None:
        params.append(int(exclude_id))
        sql += f" AND s.id <> ${len(params)}"
    return await fetch_one(sql + " LIMIT 1", *params, conn=conn)


async def assert_no_pending_submission(conn: Any, employee_id: str) -> None:
    """Dipakai activate/deactivate: karyawan dengan submission hr_employee tertunda → 409."""
    if await _pending_submission(conn, employee_id, None):
        raise EmployeeValidationError(
            409, "PENDING_SUBMISSION",
            "Karyawan ini masih memiliki perubahan data yang menunggu otorisasi. Selesaikan terlebih dahulu.",
        )


# ── Guard submit ──────────────────────────────────────────────────────────────

@asynccontextmanager
async def employee_submit_guard(
    payload: dict, branch_code: str, exclude_submission_id: int | None = None,
) -> AsyncIterator[None]:
    """Validasi server + hold guard; mengganti isi `payload` dengan payload kanonik sebelum dipersist."""
    try:
        canon = canonicalize(payload, branch_code)
    except Exception as e:  # noqa: BLE001
        raise EmployeeGuardError(422, "VALIDATION_ERROR", safe_error(e)) from None
    async with transaction() as conn:
        await execute("SELECT pg_advisory_xact_lock(hashtext($1))", lock_key(canon["employee_id"]), conn=conn)
        if await _pending_submission(conn, canon["employee_id"], exclude_submission_id):
            raise EmployeeGuardError(
                409, "PENDING_SUBMISSION",
                "Karyawan ini masih memiliki perubahan yang menunggu otorisasi. "
                "Selesaikan (otorisasi/tolak) terlebih dahulu.",
            )
        try:
            await _validate_db(conn, canon, branch_code)
        except EmployeeValidationError as e:
            raise EmployeeGuardError(e.status, e.code, str(e)) from None
        except Exception as e:  # noqa: BLE001
            raise EmployeeGuardError(422, "VALIDATION_ERROR", safe_error(e)) from None
        payload.clear()
        payload.update(canon)
        yield


# ── Dispatcher ────────────────────────────────────────────────────────────────

async def dispatch_employee(payload: dict, user_id: str, branch_code: str) -> int:
    """Hitung ulang & tulis karyawan (create/edit) dalam SATU transaksi. Return `individuid`."""
    del user_id  # maker tercatat di otorisasi.submission
    canon = canonicalize(dict(payload or {}), branch_code)
    branch = branch_code.strip().upper()
    async with transaction() as conn:
        await execute("SELECT pg_advisory_xact_lock(hashtext($1))", lock_key(canon["employee_id"]), conn=conn)
        ctx = await _validate_db(conn, canon, branch_code)
        if canon["action"] == "create":
            return await _create(conn, canon, branch)
        return await _edit(conn, canon, ctx)


def _val(canon: dict, key: str) -> Any:
    v = canon.get(key)
    return _dt(v) if key in _DATE_KEYS and v else v


async def _create(conn: Any, canon: dict, branch: str) -> int:
    emp_id = canon["employee_id"]
    individu_id = await next_id(conn, "individu")
    icols = list(_INDIVIDU_COLS)
    names = ", ".join(_INDIVIDU_COLS[k] for k in icols)
    marks = ", ".join(f"${i + 4}" for i in range(len(icols)))
    await execute(
        f"INSERT INTO personalia.individu (individuid, branchcode, individustatus, {names}) "
        f"VALUES ($1, $2, $3, {marks})",
        individu_id, branch, "A", *[_val(canon, k) for k in icols], conn=conn,
    )
    await execute(
        "INSERT INTO personalia.employee (employeeid, individuid, workunitid, positionid, rank, isactive, "
        "supervisorid, employeestatus, employeeentrydate, basicsalary, attendanceid) "
        "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)",
        emp_id, individu_id, canon["work_unit_id"], canon["position_id"], canon.get("rank"), "T",
        canon.get("supervisor_id"), canon["employment_status"], _val(canon, "entry_date"),
        canon["basic_salary"], canon.get("attendance_id"), conn=conn,
    )
    career_id = await next_id(conn, "careerhistory")
    await execute(
        "INSERT INTO personalia.careerhistory (careerhistoryid, employeeid, workunitid, positionid, effectivedate) "
        "VALUES ($1, $2, $3, $4, $5)",
        career_id, emp_id, canon["work_unit_id"], canon["position_id"],
        _dt(canon.get("placement_date") or canon["entry_date"]), conn=conn,
    )
    rank_id = None
    if canon.get("rank") is not None:
        rank_id = await next_id(conn, "rankhistory")
        await execute(
            "INSERT INTO personalia.rankhistory (rankhistoryid, employeeid, rank, rankeffectivedate) "
            "VALUES ($1, $2, $3, $4)",
            rank_id, emp_id, canon["rank"], _dt(canon.get("rank_effective_date") or canon["entry_date"]), conn=conn,
        )
    await execute(
        "UPDATE personalia.employee SET careerhistoryid = $1, rankhistoryid = $2 WHERE employeeid = $3",
        career_id, rank_id, emp_id, conn=conn,
    )
    for kind in CHILD_KEYS:
        for item in canon.get(kind, []):
            await _CHILD_WRITERS[kind]["insert"](conn, individu_id, item)
    return int(individu_id)


async def _edit(conn: Any, canon: dict, ctx: dict) -> int:
    emp_id, individu_id = ctx["employee_id"], ctx["individu_id"]
    for cols, table, key_col, key in (
        (_INDIVIDU_COLS, "personalia.individu", "individuid", individu_id),
        (_EMPLOYEE_COLS, "personalia.employee", "employeeid", emp_id),
    ):
        keys = [k for k in cols if k in canon]  # sparse: hanya kunci yang dikirim
        if not keys:
            continue
        sets = ", ".join(f"{cols[k]} = ${i + 1}" for i, k in enumerate(keys))
        await execute(
            f"UPDATE {table} SET {sets} WHERE {key_col} = ${len(keys) + 1}",
            *[_val(canon, k) for k in keys], key, conn=conn,
        )
    for kind in CHILD_KEYS:
        if kind not in canon:
            continue
        w = _CHILD_WRITERS[kind]
        items = canon[kind]
        keep = {i["id"] for i in items if "id" in i}
        for item in items:
            if "id" in item:
                await w["update"](conn, individu_id, item)
            else:
                await w["insert"](conn, individu_id, item)
        gone = sorted(ctx["owned"].get(kind, set()) - keep)
        if gone:
            await w["delete"](conn, individu_id, gone)
    return int(individu_id)


# ── Penulis child (insert/update/delete, selalu dibatasi individuid) ──────────

async def _fam_ins(conn: Any, iid: int, it: dict) -> None:
    await execute(
        "INSERT INTO personalia.family (familyid, individuid, gender, familyname, birthdate, birthplace, "
        "relationships, education, worksector) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)",
        await next_id(conn, "family"), iid, it.get("gender"), it["family_name"], _dt(it.get("birth_date")),
        it.get("birth_place"), it["relationship"], it.get("education"), it.get("work_sector"), conn=conn,
    )


async def _fam_upd(conn: Any, iid: int, it: dict) -> None:
    await execute(
        "UPDATE personalia.family SET gender = $1, familyname = $2, birthdate = $3, birthplace = $4, "
        "relationships = $5, education = $6, worksector = $7 WHERE familyid = $8 AND individuid = $9",
        it.get("gender"), it["family_name"], _dt(it.get("birth_date")), it.get("birth_place"),
        it["relationship"], it.get("education"), it.get("work_sector"), it["id"], iid, conn=conn,
    )


async def _fam_del(conn: Any, iid: int, ids: list[int]) -> None:
    await execute(
        "DELETE FROM personalia.family WHERE familyid = ANY(CAST($1 AS INTEGER[])) AND individuid = $2",
        ids, iid, conn=conn,
    )


def _edu_writers(etype: str, child_table: str, value_key: str) -> dict:
    # `etype`/`child_table` = konstanta kode (bukan input user).
    async def _child(conn: Any, edu_id: int, it: dict) -> None:
        # upsert: id baru dari next_id bisa bertabrakan dengan baris yatim legacy di tabel child
        await execute(
            f"INSERT INTO personalia.{child_table} (educationid, educationname) VALUES ($1, $2) "
            "ON CONFLICT (educationid) DO UPDATE SET educationname = EXCLUDED.educationname",
            edu_id, it[value_key], conn=conn,
        )

    async def ins(conn: Any, iid: int, it: dict) -> None:
        edu_id = await next_id(conn, "education")
        await execute(
            "INSERT INTO personalia.education (educationid, individuid, eduyear, eduinstitution, educationtype) "
            "VALUES ($1, $2, $3, $4, $5)",
            edu_id, iid, it.get("edu_year"), it.get("institution"), etype, conn=conn,
        )
        await _child(conn, edu_id, it)

    async def upd(conn: Any, iid: int, it: dict) -> None:
        await execute(
            "UPDATE personalia.education SET eduyear = $1, eduinstitution = $2 "
            "WHERE educationid = $3 AND individuid = $4 AND educationtype = $5",
            it.get("edu_year"), it.get("institution"), it["id"], iid, etype, conn=conn,
        )
        await _child(conn, it["id"], it)

    async def dele(conn: Any, iid: int, ids: list[int]) -> None:
        scoped = (
            "SELECT educationid FROM personalia.education "
            "WHERE individuid = $2 AND educationtype = $3 AND educationid = ANY(CAST($1 AS INTEGER[]))"
        )
        await execute(
            f"DELETE FROM personalia.{child_table} WHERE educationid IN ({scoped})", ids, iid, etype, conn=conn
        )
        await execute(
            "DELETE FROM personalia.education WHERE individuid = $2 AND educationtype = $3 "
            "AND educationid = ANY(CAST($1 AS INTEGER[]))", ids, iid, etype, conn=conn,
        )

    return {"insert": ins, "update": upd, "delete": dele}


def _simple_writers(table: str, pk: str, cols: tuple[tuple[str, str], ...], id_alias: str) -> dict:
    """Tabel flat (workexperience/organizationexperience): cols = ((kolom_db, kunci_payload), ...)."""
    names = ", ".join(c for c, _ in cols)

    async def ins(conn: Any, iid: int, it: dict) -> None:
        marks = ", ".join(f"${i + 3}" for i in range(len(cols)))
        await execute(
            f"INSERT INTO personalia.{table} ({pk}, individuid, {names}) VALUES ($1, $2, {marks})",
            await next_id(conn, id_alias), iid, *[it.get(k) for _, k in cols], conn=conn,
        )

    async def upd(conn: Any, iid: int, it: dict) -> None:
        sets = ", ".join(f"{c} = ${i + 1}" for i, (c, _) in enumerate(cols))
        n = len(cols)
        await execute(
            f"UPDATE personalia.{table} SET {sets} WHERE {pk} = ${n + 1} AND individuid = ${n + 2}",
            *[it.get(k) for _, k in cols], it["id"], iid, conn=conn,
        )

    async def dele(conn: Any, iid: int, ids: list[int]) -> None:
        await execute(
            f"DELETE FROM personalia.{table} WHERE {pk} = ANY(CAST($1 AS INTEGER[])) AND individuid = $2",
            ids, iid, conn=conn,
        )

    return {"insert": ins, "update": upd, "delete": dele}


async def _sem_child(conn: Any, tid: int, it: dict) -> None:
    await execute(
        "INSERT INTO personalia.trainingseminar (trainingid, status, year) VALUES ($1, $2, $3) "
        "ON CONFLICT (trainingid) DO UPDATE SET status = EXCLUDED.status, year = EXCLUDED.year",
        tid, it.get("status"), it.get("year"), conn=conn,
    )


async def _sem_ins(conn: Any, iid: int, it: dict) -> None:
    tid = await next_id(conn, "training")
    await execute(
        "INSERT INTO personalia.training (trainingid, individuid, materi, institution, trainingtype) "
        "VALUES ($1, $2, $3, $4, 'S')", tid, iid, it["topic"], it.get("institution"), conn=conn,
    )
    await _sem_child(conn, tid, it)


async def _sem_upd(conn: Any, iid: int, it: dict) -> None:
    await execute(
        "UPDATE personalia.training SET materi = $1, institution = $2 "
        "WHERE trainingid = $3 AND individuid = $4 AND trainingtype = 'S'",
        it["topic"], it.get("institution"), it["id"], iid, conn=conn,
    )
    await _sem_child(conn, it["id"], it)


async def _sem_del(conn: Any, iid: int, ids: list[int]) -> None:
    await execute(
        "DELETE FROM personalia.trainingseminar WHERE trainingid IN (SELECT trainingid FROM personalia.training "
        "WHERE individuid = $2 AND trainingtype = 'S' AND trainingid = ANY(CAST($1 AS INTEGER[])))",
        ids, iid, conn=conn,
    )
    await execute(
        "DELETE FROM personalia.training WHERE individuid = $2 AND trainingtype = 'S' "
        "AND trainingid = ANY(CAST($1 AS INTEGER[]))", ids, iid, conn=conn,
    )


_CHILD_WRITERS: dict[str, dict] = {
    "families": {"insert": _fam_ins, "update": _fam_upd, "delete": _fam_del},
    "formal_educations": _edu_writers("F", "formaleducation", "education_level"),
    "nonformal_educations": _edu_writers("N", "nonformaleducation", "name"),
    "work_experiences": _simple_writers(
        "workexperience", "workexperienceid",
        (("workyear", "year"), ("workinstitution", "institution"), ("workposition", "position"),
         ("workjobdesk", "job_desk")), "workexperience",
    ),
    "organization_experiences": _simple_writers(
        "organizationexperience", "organizationexperienceid",
        (("orgyear", "year"), ("orginstitution", "institution"), ("orgposition", "position"),
         ("orgjobdesk", "job_desk")), "organizationexperience",
    ),
    "training_seminars": {"insert": _sem_ins, "update": _sem_upd, "delete": _sem_del},
}
