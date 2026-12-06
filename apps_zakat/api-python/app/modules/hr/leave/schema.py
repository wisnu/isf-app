"""Pydantic v2 request models cuti kerja. `extra="forbid"` menutup celah reviewer mengubah jumlah hari."""

from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

_STRICT = ConfigDict(extra="forbid")
YEAR_PATTERN = r"^[0-9]{4}$"


class QuotaCreate(BaseModel):
    model_config = _STRICT
    actor_user_id: str = Field(min_length=1, max_length=50)
    employee_id: str = Field(min_length=1, max_length=50)
    current_year: str = Field(pattern=YEAR_PATTERN)
    current_year_plafond: int = Field(ge=0, le=365)


class QuotaUpdate(BaseModel):
    model_config = _STRICT
    actor_user_id: str = Field(min_length=1, max_length=50)
    previous_year_plafond: int = Field(ge=0, le=365)
    current_year_plafond: int = Field(ge=0, le=365)
    is_previous_allowance_taken: Literal["T", "F"] = "F"
    previous_allowance_date: Optional[date] = None
    is_current_allowance_taken: Literal["T", "F"] = "F"
    current_allowance_date: Optional[date] = None


class ActorBody(BaseModel):
    model_config = _STRICT
    actor_user_id: str = Field(min_length=1, max_length=50)


class YearRolloverBody(ActorBody):
    year: str = Field(pattern=YEAR_PATTERN, description="Tahun yang ditutup (mis. 2026 → plafond pindah ke 2027)")


class RegularPart(BaseModel):
    model_config = _STRICT
    offwork_begin: date
    offwork_end: date
    offwork_year: str = Field(pattern=YEAR_PATTERN)
    note: Optional[str] = Field(default=None, max_length=300)


class MaternityPart(BaseModel):
    model_config = _STRICT
    offwork_begin: date
    offwork_end: date
    maternity_type: Literal["M", "K"] = "M"
    children: int = Field(default=0, ge=0, le=20)
    estimate_date: Optional[date] = None


class PermitPart(BaseModel):
    model_config = _STRICT
    offwork_begin: date
    offwork_end: date
    permit_description: int = Field(ge=0, le=8)
    description: Optional[str] = Field(default=None, max_length=300)


class RequestCreate(BaseModel):
    """Pengajuan cuti. `employee_id` diabaikan untuk non-HR (dipaksa ke karyawan login)."""

    model_config = _STRICT
    actor_user_id: str = Field(min_length=1, max_length=50)
    employee_id: Optional[str] = Field(default=None, max_length=50)
    application_date: date
    offwork_address: str = Field(min_length=1, max_length=300)
    leave_type: Literal["R", "M", "P"]
    regular: Optional[RegularPart] = None
    maternity: Optional[MaternityPart] = None
    permit: Optional[PermitPart] = None

    @model_validator(mode="after")
    def _one_subtype(self) -> "RequestCreate":
        part = {"R": self.regular, "M": self.maternity, "P": self.permit}[self.leave_type]
        if part is None:
            raise ValueError(f"Bagian detail untuk leave_type {self.leave_type} wajib diisi.")
        if part.offwork_end < part.offwork_begin:
            raise ValueError("Tanggal selesai tidak boleh sebelum tanggal mulai.")
        return self


class ReviewBody(BaseModel):
    """Tahap 1 (Review). Tidak ada field jumlah hari: reviewer hanya menyetujui atau menolak."""

    model_config = _STRICT
    actor_user_id: str = Field(min_length=1, max_length=50)
    decision: Literal["S", "T"]
    rejection_reason: Optional[str] = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def _reason_on_reject(self) -> "ReviewBody":
        if self.decision == "T" and not (self.rejection_reason or "").strip():
            raise ValueError("Alasan penolakan wajib diisi.")
        return self


class ActivateBody(ActorBody):
    """Tahap 2 (Aktivasi). Tanggal tunjangan opsional; hanya untuk cuti tahunan (R)."""

    allowance_taken_date: Optional[date] = None
