"""Skema request kehadiran. `extra="forbid"`: field di luar kontrak (mis. tanggal/status dari STAFF) → 422."""

from __future__ import annotations

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.hr.attendance.rules import parse_hhmm


class ClockBody(BaseModel):
    """Absen mandiri: HANYA jenis (IN/OUT) + catatan. Tanggal, jam, dan status ditentukan server."""

    model_config = ConfigDict(extra="forbid")

    clock_type: Literal["IN", "OUT"]
    notes: str | None = Field(default=None, max_length=300)


def _check_hhmm(value: str | None) -> str | None:
    if value is None or not str(value).strip():
        return None
    try:
        parse_hhmm(value)
    except ValueError:
        raise ValueError("jam harus format HH:MM") from None
    return str(value).strip()


class ManualBody(BaseModel):
    """Absensi manual HRD (tanggal lampau diperbolehkan, tidak boleh melewati hari ini)."""

    model_config = ConfigDict(extra="forbid")

    employee_id: str = Field(min_length=1, max_length=20)
    attendance_date: date
    attendance_status: Literal["H", "I", "S", "A", "C", "T"]
    arrive_time: str | None = Field(default=None, max_length=5)
    return_time: str | None = Field(default=None, max_length=5)
    attendance_symbol: str | None = Field(default=None, max_length=10)
    notes: str | None = Field(default=None, max_length=300)

    @field_validator("arrive_time", "return_time")
    @classmethod
    def _check_times(cls, v: str | None) -> str | None:
        return _check_hhmm(v)


class UpdateBody(BaseModel):
    """Koreksi absensi. `employee_id` & `attendance_date` TIDAK bisa diubah (tidak ada di kontrak)."""

    model_config = ConfigDict(extra="forbid")

    attendance_status: Literal["H", "I", "S", "A", "C", "T"]
    arrive_time: str | None = Field(default=None, max_length=5)
    return_time: str | None = Field(default=None, max_length=5)
    attendance_symbol: str | None = Field(default=None, max_length=10)
    notes: str | None = Field(default=None, max_length=300)

    @field_validator("arrive_time", "return_time")
    @classmethod
    def _check_times(cls, v: str | None) -> str | None:
        return _check_hhmm(v)


class ImportCommitBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preview_token: UUID
