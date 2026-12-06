from __future__ import annotations

import re

from pydantic import BaseModel, Field, field_validator

ATTENDANCE_STATUSES = ("H", "I", "A", "C", "T", "S")
# Set karakter legacy: kode seperti '*', '?', 'I/PC', 'H, I/DT' dipakai ribuan baris `attendance`.
SYMBOL_PATTERN = r"^[A-Za-z0-9_.*?/, -]{1,10}$"
_SYMBOL_RE = re.compile(r"^[A-Z0-9_.*?/, -]{1,10}$")


def _desc(v: str) -> str:
    v = " ".join((v or "").split())
    if not v:
        raise ValueError("Keterangan wajib diisi.")
    return v


def _status(v: str) -> str:
    v = (v or "").strip().upper()
    if v not in ATTENDANCE_STATUSES:
        raise ValueError("Status absensi harus salah satu dari H, I, A, C, T, S.")
    return v


class AttendanceCodeCreate(BaseModel):
    symbol: str = Field(max_length=10)
    description: str = Field(min_length=1, max_length=100)
    attendance_status: str
    updated_by: str | None = None

    @field_validator("symbol")
    @classmethod
    def _symbol(cls, v: str) -> str:
        v = (v or "").strip().upper()
        if not _SYMBOL_RE.fullmatch(v):
            raise ValueError("Kode hanya boleh huruf/angka dan . - _ * ? / , spasi (maks 10 karakter).")
        return v

    @field_validator("description")
    @classmethod
    def _d(cls, v: str) -> str:
        return _desc(v)

    @field_validator("attendance_status")
    @classmethod
    def _s(cls, v: str) -> str:
        return _status(v)


class AttendanceCodeUpdate(BaseModel):
    description: str = Field(min_length=1, max_length=100)
    attendance_status: str
    updated_by: str | None = None

    @field_validator("description")
    @classmethod
    def _d(cls, v: str) -> str:
        return _desc(v)

    @field_validator("attendance_status")
    @classmethod
    def _s(cls, v: str) -> str:
        return _status(v)
