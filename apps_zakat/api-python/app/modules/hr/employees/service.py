"""Karyawan & profil HR: daftar, profil lengkap (tier PII), aktivasi, cek ketersediaan, foto.

Tulis tambah/ubah profil TIDAK di sini — lewat otorisasi `hr_employee` (lihat `authorization.py`).
Semua query individu/employee memakai proyeksi kolom eksplisit; tanggal dikembalikan ISO.
Tidak ada logger yang mencetak data karyawan (PII).
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, time
from pathlib import Path
from typing import Any

from app.core.uploads import UploadError
from app.modules.hr import access
from app.modules.hr.employees import authorization as auth
from app.modules.hr.employees.schema import ActivateBody, DeactivateBody, EMPLOYEE_ID_RE
from app.modules.hr.errors import HrError, conflict, invalid, not_found
from app.modules.hr.ids import next_id
from app.shared.config import settings
from app.shared.db import execute, fetch_all, fetch_one, transaction
from app.shared.scope import add_branch_filter

PHOTO_TYPES = {"profile": "photo1", "signature": "photo2", "initial_paraf": "photo3"}
PHOTO_FULL_OWNER_ONLY = frozenset({"signature", "initial_paraf"})
MAX_PHOTO_BYTES = 2 * 1024 * 1024
_CHUNK = 64 * 1024
_JPEG, _PNG = b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n"
_PHOTO_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,20}_(profile|signature|initial_paraf)_[0-9a-f]{32}\.(jpg|png)$")

_SORT = {
    "employee_id": "e.employeeid",
    "full_name": "i.individuname",
    "entry_date": "e.employeeentrydate",
    "work_unit_name": "w.description",
    "rank": "e.rank",
}
_LIST_FROM = (
    "FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid "
    "LEFT JOIN personalia.workunit w ON w.workunitid = e.workunitid "
    "LEFT JOIN personalia.position p ON p.positionid = e.positionid WHERE TRUE"
)


def _escape_like(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _norm_emp_id(employee_id: str) -> str:
    v = (employee_id or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,20}", v):
        raise not_found("Karyawan tidak ditemukan.")
    return v


# ── Daftar ────────────────────────────────────────────────────────────────────

async def list_employees(
    *, search: str | None, work_unit_id: str | None, position_id: str | None, employment_status: str | None,
    is_active: str | None, branch: str | None, page: int, page_size: int, sort: str, order: str,
    scope_branch: str | None, pii_tier: str, viewer_user_id: str | None,
) -> dict[str, Any]:
    if employment_status and employment_status.upper() not in ("T", "K", "M", "S"):
        raise invalid("Status karyawan harus T, K, M, atau S.")
    if is_active and is_active.upper() not in ("T", "F"):
        raise invalid("is_active harus T atau F.")
    where = ""
    params: list[Any] = []
    if search and search.strip():
        params.append(f"%{_escape_like(search.strip())}%")
        where += (
            f" AND (e.employeeid ILIKE ${len(params)} ESCAPE '\\' "
            f"OR i.individuname ILIKE ${len(params)} ESCAPE '\\')"
        )
    for value, col, upper in (
        (work_unit_id, "e.workunitid", True), (position_id, "e.positionid", True),
        (employment_status, "e.employeestatus", True), (is_active, "e.isactive", True),
        (branch, "i.branchcode", False),
    ):
        if value and value.strip():
            params.append(value.strip().upper() if upper else value.strip())
            where += f" AND {col} = ${len(params)}"
    base, params = add_branch_filter(f"{_LIST_FROM}{where}", params, "i.branchcode", scope_branch)
    base += await access.visibility_clause(pii_tier, viewer_user_id, params, "e")
    total = (await fetch_one(f"SELECT COUNT(*) AS cnt {base}", *params))["cnt"]
    col = _SORT.get(sort, "i.individuname")
    direction = "DESC" if order.lower() == "desc" else "ASC"
    n = len(params)
    rows = await fetch_all(
        "SELECT e.employeeid AS employee_id, i.individuname AS full_name, i.initialname AS initial_name, "
        "i.gender AS gender, e.workunitid AS work_unit_id, w.description AS work_unit_name, "
        "e.positionid AS position_id, p.description AS position_name, e.rank AS rank, "
        "e.employeestatus AS employment_status, to_char(e.employeeentrydate, 'YYYY-MM-DD') AS entry_date, "
        "e.isactive AS is_active, i.branchcode AS branch_code "
        f"{base} ORDER BY {col} {direction}, e.employeeid ASC LIMIT ${n + 1} OFFSET ${n + 2}",
        *params, page_size, (page - 1) * page_size,
    )
    return {
        "rows": rows,
        "pagination": {
            "page": page, "page_size": page_size, "total": total,
            "total_pages": (total + page_size - 1) // page_size,
        },
    }


# ── Profil ────────────────────────────────────────────────────────────────────

_PROFILE_SQL = (
    "SELECT e.employeeid AS employee_id, e.individuid AS _individu_id, i.individuname AS full_name, "
    "i.initialname AS initial_name, i.gender AS gender, i.birthplace AS birth_place, "
    "to_char(i.birthdate, 'YYYY-MM-DD') AS birth_date, i.identitytype AS identity_type, "
    "i.identitynumber AS identity_number, i.dependent AS dependent, e.supervisorid AS supervisor_id, "
    "sii.individuname AS supervisor_name, e.employeestatus AS employment_status, "
    "to_char(e.employeeentrydate, 'YYYY-MM-DD') AS entry_date, e.rank AS rank, "
    "e.workunitid AS work_unit_id, w.description AS work_unit_name, e.positionid AS position_id, "
    "p.description AS position_name, i.phonenumber AS personal_phone, "
    "i.mobilenumberpersonal AS mobile_personal, i.mobilenumbercorporate AS mobile_corporate, "
    "i.emailpersonal AS personal_email, i.emailcorporate AS corporate_email, "
    "i.formaleducation AS formal_education, i.marital AS marital, i.religion AS religion, "
    "i.addressstreet AS address_street, i.addresskelurahan AS address_kelurahan, "
    "i.addresskecamatan AS address_kecamatan, i.addresscity AS address_city, "
    "i.addresspostalcode AS address_postal_code, i.accountno AS account_no, e.basicsalary AS basic_salary, "
    "e.attendanceid AS attendance_id, e.isactive AS is_active, "
    "to_char(e.nonactivedate, 'YYYY-MM-DD') AS nonactive_date, e.nonactivedescription AS nonactive_description, "
    "i.individustatus AS individu_status, i.branchcode AS branch_code, "
    "(COALESCE(i.photo1, '') <> '') AS has_profile_photo, (COALESCE(i.photo2, '') <> '') AS has_signature, "
    "(COALESCE(i.photo3, '') <> '') AS has_initial_paraf "
    "FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid "
    "LEFT JOIN personalia.workunit w ON w.workunitid = e.workunitid "
    "LEFT JOIN personalia.position p ON p.positionid = e.positionid "
    "LEFT JOIN personalia.employee se ON se.employeeid = e.supervisorid "
    "LEFT JOIN personalia.individu sii ON sii.individuid = se.individuid "
    "WHERE e.employeeid = $1"
)
_CHILD_SQL: dict[str, tuple[str, str]] = {
    # key → (SQL, parameter: 'i' = individuid, 'e' = employeeid). Diskriminator = konstanta.
    "families": (
        "SELECT familyid AS id, relationships AS relationship, gender, familyname AS family_name, "
        "birthplace AS birth_place, to_char(birthdate, 'YYYY-MM-DD') AS birth_date, education, "
        "worksector AS work_sector FROM personalia.family WHERE individuid = $1 ORDER BY familyid", "i"),
    "formal_educations": (
        "SELECT ed.educationid AS id, ed.eduyear AS edu_year, ed.eduinstitution AS institution, "
        "f.educationname AS education_level FROM personalia.education ed "
        "LEFT JOIN personalia.formaleducation f ON f.educationid = ed.educationid "
        "WHERE ed.individuid = $1 AND ed.educationtype = 'F' ORDER BY ed.educationid", "i"),
    "nonformal_educations": (
        "SELECT ed.educationid AS id, ed.eduyear AS edu_year, ed.eduinstitution AS institution, "
        "n.educationname AS name FROM personalia.education ed "
        "LEFT JOIN personalia.nonformaleducation n ON n.educationid = ed.educationid "
        "WHERE ed.individuid = $1 AND ed.educationtype = 'N' ORDER BY ed.educationid", "i"),
    "work_experiences": (
        "SELECT workexperienceid AS id, workyear AS year, workinstitution AS institution, "
        "workposition AS position, workjobdesk AS job_desk FROM personalia.workexperience "
        "WHERE individuid = $1 ORDER BY workexperienceid", "i"),
    "organization_experiences": (
        "SELECT organizationexperienceid AS id, orgyear AS year, orginstitution AS institution, "
        "orgposition AS position, orgjobdesk AS job_desk FROM personalia.organizationexperience "
        "WHERE individuid = $1 ORDER BY organizationexperienceid", "i"),
    "training_seminars": (
        "SELECT t.trainingid AS id, t.materi AS topic, t.institution AS institution, s.year AS year, "
        "s.status AS status FROM personalia.training t "
        "LEFT JOIN personalia.trainingseminar s ON s.trainingid = t.trainingid "
        "WHERE t.individuid = $1 AND t.trainingtype = 'S' ORDER BY t.trainingid", "i"),
    "career_histories": (
        "SELECT ch.careerhistoryid AS id, ch.workunitid AS work_unit_id, w.description AS work_unit_name, "
        "ch.positionid AS position_id, p.description AS position_name, "
        "to_char(ch.effectivedate, 'YYYY-MM-DD') AS effective_date FROM personalia.careerhistory ch "
        "LEFT JOIN personalia.workunit w ON w.workunitid = ch.workunitid "
        "LEFT JOIN personalia.position p ON p.positionid = ch.positionid "
        "WHERE ch.employeeid = $1 ORDER BY ch.effectivedate DESC, ch.careerhistoryid DESC", "e"),
    "rank_histories": (
        "SELECT rankhistoryid AS id, rank, to_char(rankeffectivedate, 'YYYY-MM-DD') AS effective_date "
        "FROM personalia.rankhistory WHERE employeeid = $1 "
        "ORDER BY rankeffectivedate DESC, rankhistoryid DESC", "e"),
    "contract_histories": (
        "SELECT contractno AS contract_no, to_char(initialcontractperiod, 'YYYY-MM-DD') AS start_date, "
        "to_char(endcontractperiod, 'YYYY-MM-DD') AS end_date, description "
        "FROM personalia.contracthistory WHERE employeeid = $1 ORDER BY initialcontractperiod DESC, contractno", "e"),
    "active_histories": (
        "SELECT historyid AS id, activestatus AS active_status, description, "
        "to_char(changedate, 'YYYY-MM-DD') AS change_date FROM personalia.employeeactivehistory "
        "WHERE employeeid = $1 ORDER BY changedate DESC, historyid DESC", "e"),
    # Orphan-safe: induk training boleh hilang (LEFT JOIN) & hanya induk bertipe 'E' yang dianggap sah.
    "trainings": (
        "SELECT et.trainingid AS id, t.materi AS topic, t.institution AS institution, "
        "to_char(et.trainingdate, 'YYYY-MM-DD') AS start_date, to_char(et.trainingdateend, 'YYYY-MM-DD') "
        "AS end_date, et.traininglocation AS location, et.trainingvalue AS cost_amount, "
        "et.certificate AS certificate FROM personalia.employeetraining et "
        "LEFT JOIN personalia.training t ON t.trainingid = et.trainingid AND t.trainingtype = 'E' "
        "WHERE et.employeeid = $1 ORDER BY et.trainingdate DESC, et.trainingid DESC", "e"),
    "achievements": (
        "SELECT achievementid AS id, achievementname AS achievement_name, institution, "
        "to_char(achievementdate, 'YYYY-MM-DD') AS achievement_date FROM personalia.achievement "
        "WHERE employeeid = $1 ORDER BY achievementdate DESC, achievementid DESC", "e"),
}


async def get_employee(
    employee_id: str, *, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None,
) -> dict:
    emp_id = _norm_emp_id(employee_id)
    level = await access.employee_level(
        emp_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id
    )
    profile = await fetch_one(_PROFILE_SQL, emp_id)
    if not profile:
        raise not_found("Karyawan tidak ditemukan.")
    individu_id = profile.pop("_individu_id")
    for key, (sql, by) in _CHILD_SQL.items():
        profile[key] = await fetch_all(sql, individu_id if by == "i" else emp_id)
    profile = access.mask_profile(profile, level)
    profile["access_level"] = level
    return profile


# ── Cek ketersediaan ──────────────────────────────────────────────────────────

async def check_availability(
    *, employee_id: str | None, attendance_id: str | None, exclude_employee_id: str | None,
) -> dict:
    if bool(employee_id and employee_id.strip()) == bool(attendance_id and attendance_id.strip()):
        raise invalid("Isi tepat salah satu: employee_id atau attendance_id.")
    if employee_id and employee_id.strip():
        value = employee_id.strip().upper()
        if not EMPLOYEE_ID_RE.fullmatch(value):
            raise invalid("Format NIP tidak valid.")
        row = await fetch_one("SELECT 1 AS x FROM personalia.employee WHERE upper(employeeid) = $1 LIMIT 1", value)
    else:
        value = (attendance_id or "").strip().upper()
        if not EMPLOYEE_ID_RE.fullmatch(value):
            raise invalid("Format kode absensi tidak valid.")
        excl = (exclude_employee_id or "").strip().upper()
        row = await fetch_one(
            "SELECT 1 AS x FROM personalia.employee WHERE upper(attendanceid) = $1 "
            "AND upper(employeeid) <> $2 LIMIT 1", value, excl,
        )
    return {"available": row is None}


# ── Aktivasi / non-aktivasi ───────────────────────────────────────────────────

async def _individu_in_external_use(conn: Any, individu_id: int, employee_id: str) -> bool:
    """True bila individu masih terhubung ke peran eksternal aktif (Grup 2) atau account manager aktif."""
    for sql, arg in (
        ("SELECT 1 AS x FROM personalia.regionrepresentation WHERE individuid = $1 LIMIT 1", individu_id),
        ("SELECT 1 AS x FROM personalia.externalcontact WHERE individuid = $1 LIMIT 1", individu_id),
        ("SELECT 1 AS x FROM fund.marketer WHERE employeeid = $1 AND status = 'A' LIMIT 1", employee_id),
    ):
        if await fetch_one(sql, arg, conn=conn):
            return True
    return False


async def _lock_employee(conn: Any, employee_id: str, scope_branch: str | None) -> dict:
    await execute("SELECT pg_advisory_xact_lock(hashtext($1))", auth.lock_key(employee_id), conn=conn)
    sql = (
        "SELECT e.employeeid AS employee_id, e.individuid AS individu_id, e.isactive AS is_active "
        "FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid "
        "WHERE e.employeeid = $1"
    )
    sql, params = add_branch_filter(sql, [employee_id], "i.branchcode", scope_branch)
    row = await fetch_one(sql + " FOR UPDATE OF e", *params, conn=conn)
    if not row:
        raise not_found("Karyawan tidak ditemukan.")
    try:
        await auth.assert_no_pending_submission(conn, row["employee_id"])
    except auth.EmployeeValidationError as e:
        raise HrError(e.status, e.code, str(e)) from None
    return row


def _dt(d: Any) -> datetime:
    return datetime.combine(d, time.min)


async def deactivate(employee_id: str, body: DeactivateBody, *, scope_branch: str | None) -> dict:
    emp_id = _norm_emp_id(employee_id)
    async with transaction() as conn:
        row = await _lock_employee(conn, emp_id, scope_branch)
        if row["is_active"] != "T":
            raise conflict("ALREADY_INACTIVE", "Karyawan sudah non-aktif.")
        await execute(
            "UPDATE personalia.employee SET isactive = 'F', nonactivedate = $1, nonactivedescription = $2 "
            "WHERE employeeid = $3", _dt(body.effective_date), body.description, row["employee_id"], conn=conn,
        )
        individu_off = not await _individu_in_external_use(conn, row["individu_id"], row["employee_id"])
        if individu_off:
            await execute(
                "UPDATE personalia.individu SET individustatus = 'N' WHERE individuid = $1",
                row["individu_id"], conn=conn,
            )
        await _history(conn, row["employee_id"], "F", body.description, body.effective_date)
    return {"employee_id": row["employee_id"], "is_active": "F", "individu_deactivated": individu_off}


async def activate(employee_id: str, body: ActivateBody, *, scope_branch: str | None) -> dict:
    emp_id = _norm_emp_id(employee_id)
    async with transaction() as conn:
        row = await _lock_employee(conn, emp_id, scope_branch)
        if row["is_active"] == "T":
            raise conflict("ALREADY_ACTIVE", "Karyawan sudah aktif.")
        await execute(
            "UPDATE personalia.employee SET isactive = 'T', nonactivedate = NULL, nonactivedescription = NULL "
            "WHERE employeeid = $1", row["employee_id"], conn=conn,
        )
        await execute(
            "UPDATE personalia.individu SET individustatus = 'A' WHERE individuid = $1", row["individu_id"], conn=conn
        )
        await _history(conn, row["employee_id"], "T", body.description, body.effective_date)
    return {"employee_id": row["employee_id"], "is_active": "T"}


async def _history(conn: Any, employee_id: str, status: str, description: str | None, when: Any) -> None:
    await execute(
        "INSERT INTO personalia.employeeactivehistory (historyid, employeeid, activestatus, description, changedate) "
        "VALUES ($1, $2, $3, $4, $5)",
        await next_id(conn, "employeeactivehistory"), employee_id, status, description, _dt(when), conn=conn,
    )


# ── Foto ──────────────────────────────────────────────────────────────────────

def photo_dir() -> Path:
    base = (settings.jobdesk_repo_dir or "").strip()
    if not base:
        raise UploadError(503, "STORAGE_UNAVAILABLE", "Penyimpanan file belum dikonfigurasi.")
    return Path(base).resolve() / "employee-photos"


def sniff_image(data: bytes) -> str | None:
    if data.startswith(_JPEG):
        return "jpg"
    if data.startswith(_PNG):
        return "png"
    return None


async def read_image_upload(file: Any) -> tuple[bytes, str]:
    """Baca upload foto (stream, maks 2 MB) → (isi, ext tervalidasi magic bytes)."""
    name = (getattr(file, "filename", None) or "").strip().lower()
    claimed = name.rsplit(".", 1)[-1] if "." in name else ""
    if claimed not in ("jpg", "jpeg", "png"):
        raise UploadError(415, "UNSUPPORTED_MEDIA_TYPE", "Format file tidak didukung. Hanya .jpg, .jpeg, .png.")
    buf = bytearray()
    while True:
        chunk = await file.read(_CHUNK)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > MAX_PHOTO_BYTES:
            raise UploadError(413, "PAYLOAD_TOO_LARGE", "Ukuran file melebihi batas 2 MB.")
    if not buf:
        raise UploadError(422, "VALIDATION_ERROR", "File kosong.")
    real = sniff_image(bytes(buf))
    if real is None or (real == "png") != (claimed == "png"):
        raise UploadError(422, "VALIDATION_ERROR", "Isi file bukan gambar JPEG/PNG yang valid atau tidak sesuai ekstensi.")
    return bytes(buf), real


def _safe_photo_path(stored_name: str | None) -> Path | None:
    name = (stored_name or "").strip()
    if not _PHOTO_NAME_RE.fullmatch(name):
        return None
    base = photo_dir()
    target = (base / name).resolve()
    if not target.is_relative_to(base) or not target.is_file():
        return None
    return target


async def upload_photo(
    employee_id: str, photo_type: str, data: bytes, ext: str, *, scope_branch: str | None,
) -> dict:
    column = PHOTO_TYPES.get(photo_type)
    if column is None:
        raise invalid("photo_type harus profile, signature, atau initial_paraf.")
    emp_id = _norm_emp_id(employee_id)
    base = photo_dir()
    new_name: str | None = None
    old_name: str | None = None
    try:
        async with transaction() as conn:
            sql, params = add_branch_filter(
                "SELECT e.employeeid AS employee_id, e.individuid AS individu_id, "
                f"i.{column} AS old_photo FROM personalia.employee e "
                "JOIN personalia.individu i ON i.individuid = e.individuid WHERE e.employeeid = $1",
                [emp_id], "i.branchcode", scope_branch,
            )
            row = await fetch_one(sql + " FOR UPDATE OF e", *params, conn=conn)
            if not row:
                raise not_found("Karyawan tidak ditemukan.")
            old_name = row["old_photo"]
            real_id = row["employee_id"]
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,20}", real_id):
                raise invalid("NIP tidak valid untuk penyimpanan foto.")
            new_name = f"{real_id}_{photo_type}_{uuid.uuid4().hex}.{ext}"
            try:
                base.mkdir(parents=True, exist_ok=True)
                target = (base / new_name).resolve()
                if not target.is_relative_to(base):
                    raise UploadError(422, "VALIDATION_ERROR", "Path file tidak valid.")
                target.write_bytes(data)
            except OSError:
                raise UploadError(503, "STORAGE_UNAVAILABLE", "Penyimpanan file tidak tersedia.") from None
            await execute(
                f"UPDATE personalia.individu SET {column} = $1 WHERE individuid = $2",  # column = whitelist konstan
                new_name, row["individu_id"], conn=conn,
            )
    except Exception:
        _unlink(new_name)  # DB gagal/rollback → jangan tinggalkan berkas yatim
        raise
    if old_name and old_name != new_name:
        _unlink(old_name)
    return {"employee_id": real_id, "photo_type": photo_type}


def _unlink(name: str | None) -> None:
    try:
        path = _safe_photo_path(name)
        if path is not None:
            path.unlink(missing_ok=True)
    except (OSError, UploadError):
        pass


async def get_photo(
    employee_id: str, photo_type: str, *, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None,
) -> tuple[bytes, str]:
    column = PHOTO_TYPES.get(photo_type)
    if column is None:
        raise invalid("photo_type harus profile, signature, atau initial_paraf.")
    emp_id = _norm_emp_id(employee_id)
    level = await access.employee_level(
        emp_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id
    )
    if photo_type in PHOTO_FULL_OWNER_ONLY and level not in (access.LEVEL_FULL, access.LEVEL_OWNER):
        raise HrError(403, "FORBIDDEN", "Anda tidak berwenang melihat berkas ini.")
    row = await fetch_one(
        f"SELECT i.{column} AS photo FROM personalia.employee e "
        "JOIN personalia.individu i ON i.individuid = e.individuid WHERE e.employeeid = $1",
        emp_id,
    )
    path = _safe_photo_path(row["photo"] if row else None)
    if path is None:
        raise not_found("Foto tidak ditemukan.")
    data = path.read_bytes()
    kind = sniff_image(data)
    if kind is None:
        raise not_found("Foto tidak ditemukan.")
    return data, "image/png" if kind == "png" else "image/jpeg"
