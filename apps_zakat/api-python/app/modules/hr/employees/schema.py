"""Schema payload karyawan (otorisasi `hr_employee`) + body aktivasi.

Payload dari klien TIDAK dipercaya: `EmployeePayload` mengabaikan field tak dikenal
(`extra='ignore'`), memvalidasi tipe/panjang/enum, dan hasilnya dipakai sebagai payload KANONIK
yang dipersist guard & dihitung ulang dispatcher. Pesan validasi dibangun dari `loc` + `msg`
saja (tanpa nilai input → tanpa PII).
"""

from __future__ import annotations

import math
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

EMPLOYEE_ID_RE = re.compile(r"^[A-Z0-9][A-Z0-9_-]{0,19}$")
YEAR_RE = re.compile(r"^[0-9]{4}$")
EMPLOYMENT_STATUSES = frozenset({"T", "K", "M", "S"})
GENDERS = frozenset({"L", "P"})
IDENTITY_TYPES = frozenset({"K", "S", "F", "P"})
MARITAL_STATUSES = frozenset({"TK", "K", "K0", "K1", "K2", "K3", "KN"})
DATE_MIN, DATE_MAX = date(1900, 1, 1), date(2100, 12, 31)
MAX_CHILDREN = {
    "families": 20,
    "formal_educations": 20,
    "nonformal_educations": 30,
    "work_experiences": 30,
    "organization_experiences": 30,
    "training_seminars": 50,
}
CHILD_KEYS = tuple(MAX_CHILDREN)
# Kunci scalar kanonik (urutan tetap). Kunci terkunci pada edit ada di LOCKED_ON_EDIT.
SCALAR_KEYS = (
    "full_name", "initial_name", "gender", "birth_place", "birth_date", "identity_type", "identity_number",
    "dependent", "supervisor_id", "employment_status", "entry_date", "rank", "rank_effective_date",
    "work_unit_id", "position_id", "placement_date", "personal_phone", "mobile_personal", "mobile_corporate",
    "personal_email", "corporate_email", "formal_education", "marital", "religion", "address_street",
    "address_kelurahan", "address_kecamatan", "address_city", "address_postal_code", "account_no",
    "basic_salary", "attendance_id",
)
LOCKED_ON_EDIT = frozenset({"rank", "rank_effective_date", "work_unit_id", "position_id", "placement_date"})
REQUIRED_NOT_NULL = frozenset({"full_name", "initial_name", "employment_status", "entry_date"})
CREATE_REQUIRED = (
    "full_name", "initial_name", "employment_status", "entry_date", "work_unit_id", "position_id",
    "mobile_personal", "basic_salary",
)


def _clean(v: Any) -> Any:
    """Strip + kosong→None; tolak karakter kontrol (termasuk NUL yang ditolak Postgres)."""
    if v is None:
        return None
    if not isinstance(v, str):
        return v
    s = v.strip()
    if any(ord(c) < 32 or ord(c) == 127 for c in s):
        raise ValueError("mengandung karakter kontrol")
    return s or None


def _norm_code(v: Any) -> Any:
    v = _clean(v)
    return v.upper() if isinstance(v, str) else v


class _Child(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int | None = Field(default=None, gt=0)

    @field_validator("*", mode="before")
    @classmethod
    def _strip(cls, v: Any) -> Any:
        return _clean(v)


class FamilyIn(_Child):
    relationship: int = Field(ge=1, le=6)
    gender: str | None = Field(default=None, max_length=1)
    family_name: str = Field(min_length=1, max_length=100)
    birth_place: str | None = Field(default=None, max_length=60)
    birth_date: date | None = None
    education: int | None = Field(default=None, ge=0, le=8)
    work_sector: str | None = Field(default=None, max_length=100)

    @field_validator("gender")
    @classmethod
    def _gender(cls, v: str | None) -> str | None:
        v = v.upper() if v else v
        if v is not None and v not in GENDERS:
            raise ValueError("harus L atau P")
        return v

    @field_validator("birth_date")
    @classmethod
    def _bd(cls, v: date | None) -> date | None:
        return _in_range(v)


class _YearItem(_Child):
    @staticmethod
    def _year(v: str | None) -> str | None:
        if v is not None and not YEAR_RE.fullmatch(v):
            raise ValueError("tahun harus 4 digit")
        return v


class FormalEducationIn(_YearItem):
    edu_year: str | None = Field(default=None, max_length=4)
    institution: str | None = Field(default=None, max_length=100)
    education_level: int = Field(ge=0, le=8)

    @field_validator("edu_year")
    @classmethod
    def _y(cls, v: str | None) -> str | None:
        return cls._year(v)


class NonformalEducationIn(_YearItem):
    edu_year: str | None = Field(default=None, max_length=4)
    institution: str | None = Field(default=None, max_length=100)
    name: str = Field(min_length=1, max_length=100)

    @field_validator("edu_year")
    @classmethod
    def _y(cls, v: str | None) -> str | None:
        return cls._year(v)


class WorkExperienceIn(_YearItem):
    year: str | None = Field(default=None, max_length=4)
    institution: str = Field(min_length=1, max_length=100)
    position: str | None = Field(default=None, max_length=100)
    job_desk: str | None = Field(default=None, max_length=200)

    @field_validator("year")
    @classmethod
    def _y(cls, v: str | None) -> str | None:
        return cls._year(v)


class OrganizationExperienceIn(WorkExperienceIn):
    pass


class TrainingSeminarIn(_YearItem):
    year: str | None = Field(default=None, max_length=4)
    topic: str = Field(min_length=1, max_length=100)
    institution: str | None = Field(default=None, max_length=100)
    status: str | None = Field(default=None, max_length=100)

    @field_validator("year")
    @classmethod
    def _y(cls, v: str | None) -> str | None:
        return cls._year(v)


def _in_range(v: date | None) -> date | None:
    if v is not None and not (DATE_MIN <= v <= DATE_MAX):
        raise ValueError("tanggal di luar rentang wajar")
    return v


class EmployeePayload(BaseModel):
    """Payload kanonik karyawan. Field tak dikenal (before, summary, rows, photos, …) dibuang."""

    model_config = ConfigDict(extra="ignore")

    action: Literal["create", "edit"]
    employee_id: str
    full_name: str | None = Field(default=None, max_length=50)
    initial_name: str | None = Field(default=None, max_length=3)
    gender: str | None = Field(default=None, max_length=1)
    birth_place: str | None = Field(default=None, max_length=50)
    birth_date: date | None = None
    identity_type: str | None = Field(default=None, max_length=1)
    identity_number: str | None = Field(default=None, max_length=30)
    dependent: int | None = Field(default=None, ge=0, le=99)
    supervisor_id: str | None = Field(default=None, max_length=20)
    employment_status: str | None = Field(default=None, max_length=1)
    entry_date: date | None = None
    rank: int | None = Field(default=None, ge=0, le=99)
    rank_effective_date: date | None = None
    work_unit_id: str | None = Field(default=None, max_length=50)
    position_id: str | None = Field(default=None, max_length=50)
    placement_date: date | None = None
    personal_phone: str | None = Field(default=None, max_length=20)
    mobile_personal: str | None = Field(default=None, max_length=40)
    mobile_corporate: str | None = Field(default=None, max_length=40)
    personal_email: str | None = Field(default=None, max_length=60)
    corporate_email: str | None = Field(default=None, max_length=60)
    formal_education: int | None = Field(default=None, ge=0, le=8)
    marital: str | None = Field(default=None, max_length=2)
    religion: int | None = Field(default=None, ge=0, le=6)
    address_street: str | None = Field(default=None, max_length=200)
    address_kelurahan: str | None = Field(default=None, max_length=50)
    address_kecamatan: str | None = Field(default=None, max_length=50)
    address_city: str | None = Field(default=None, max_length=50)
    address_postal_code: str | None = Field(default=None, max_length=10)
    account_no: str | None = Field(default=None, max_length=20)
    basic_salary: float | None = None
    attendance_id: str | None = Field(default=None, max_length=20)
    families: list[FamilyIn] | None = None
    formal_educations: list[FormalEducationIn] | None = None
    nonformal_educations: list[NonformalEducationIn] | None = None
    work_experiences: list[WorkExperienceIn] | None = None
    organization_experiences: list[OrganizationExperienceIn] | None = None
    training_seminars: list[TrainingSeminarIn] | None = None

    @field_validator("*", mode="before")
    @classmethod
    def _strip(cls, v: Any) -> Any:
        return _clean(v)

    @field_validator("employee_id", "supervisor_id", "attendance_id", "work_unit_id", "position_id", mode="before")
    @classmethod
    def _codes(cls, v: Any) -> Any:
        return v.upper() if isinstance(v, str) else v

    @field_validator("employee_id")
    @classmethod
    def _emp_id(cls, v: str | None) -> str:
        if not v or not EMPLOYEE_ID_RE.fullmatch(v):
            raise ValueError("NIP hanya huruf/angka/'-'/'_' (maks 20 karakter)")
        return v

    @field_validator("attendance_id", "supervisor_id")
    @classmethod
    def _opt_code(cls, v: str | None) -> str | None:
        if v is not None and not EMPLOYEE_ID_RE.fullmatch(v):
            raise ValueError("format tidak valid (huruf/angka/'-'/'_', maks 20)")
        return v

    @field_validator("gender")
    @classmethod
    def _gender(cls, v: str | None) -> str | None:
        v = v.upper() if v else v
        if v is not None and v not in GENDERS:
            raise ValueError("harus L atau P")
        return v

    @field_validator("identity_type")
    @classmethod
    def _idt(cls, v: str | None) -> str | None:
        v = v.upper() if v else v
        if v is not None and v not in IDENTITY_TYPES:
            raise ValueError("tipe identitas tidak valid")
        return v

    @field_validator("employment_status")
    @classmethod
    def _est(cls, v: str | None) -> str | None:
        v = v.upper() if v else v
        if v is not None and v not in EMPLOYMENT_STATUSES:
            raise ValueError("status karyawan harus T, K, M, atau S")
        return v

    @field_validator("marital")
    @classmethod
    def _marital(cls, v: str | None) -> str | None:
        v = v.upper() if v else v
        if v is not None and v not in MARITAL_STATUSES:
            raise ValueError("status pernikahan tidak valid")
        return v

    @field_validator("personal_email", "corporate_email")
    @classmethod
    def _email(cls, v: str | None) -> str | None:
        if v is not None and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
            raise ValueError("format email tidak valid")
        return v

    @field_validator("birth_date", "entry_date", "rank_effective_date", "placement_date")
    @classmethod
    def _dates(cls, v: date | None) -> date | None:
        return _in_range(v)

    @field_validator("basic_salary", mode="before")
    @classmethod
    def _salary(cls, v: Any) -> Any:
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        if isinstance(v, bool):
            raise ValueError("gaji pokok harus numerik")
        try:
            d = Decimal(str(v).strip())
        except (InvalidOperation, ValueError):
            raise ValueError("gaji pokok harus numerik") from None
        f = float(d)
        if not math.isfinite(f) or f < 0 or f > 1e12:
            raise ValueError("gaji pokok harus numerik >= 0")
        return f


def _fmt_errors(e: ValidationError) -> str:
    parts = []
    for item in e.errors()[:5]:
        loc = ".".join(str(p) for p in item.get("loc", ()))
        parts.append(f"{loc}: {item.get('msg', 'tidak valid')}")
    return "Payload karyawan tidak valid — " + "; ".join(parts)


def parse_payload(raw: dict) -> EmployeePayload:
    """Validasi payload klien → model; error → ValueError tanpa nilai input."""
    try:
        return EmployeePayload.model_validate(raw if isinstance(raw, dict) else {})
    except ValidationError as e:
        raise ValueError(_fmt_errors(e)) from None


class ActorBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    updated_by: str = Field(default="", max_length=50)  # di-inject BFF dari session


class ActivateBody(ActorBody):
    effective_date: date
    description: str | None = Field(default=None, max_length=200)

    @field_validator("description", mode="before")
    @classmethod
    def _d(cls, v: Any) -> Any:
        return _clean(v)

    @field_validator("effective_date")
    @classmethod
    def _e(cls, v: date) -> date:
        return _in_range(v)  # type: ignore[return-value]


class DeactivateBody(ActivateBody):
    # kolom employee.nonactivedescription = varchar(100); wajib diisi
    description: str = Field(min_length=1, max_length=100)  # type: ignore[assignment]
