from __future__ import annotations

import re
from datetime import date

from pydantic import BaseModel, Field, field_validator

_CODE_RE = re.compile(r"^[A-Za-z0-9_-]{1,50}$")


def _clean(v: str) -> str:
    return " ".join((v or "").split())


class WorkUnitCreate(BaseModel):
    work_unit_id: str = Field(max_length=50)
    description: str = Field(min_length=1, max_length=200)
    parent_id: str | None = Field(default=None, max_length=50)
    updated_by: str | None = None

    @field_validator("work_unit_id")
    @classmethod
    def _id(cls, v: str) -> str:
        v = v.strip().upper()
        if not _CODE_RE.fullmatch(v):
            raise ValueError("Kode bidang kerja hanya boleh huruf, angka, '-' atau '_'.")
        return v

    @field_validator("description")
    @classmethod
    def _desc(cls, v: str) -> str:
        v = _clean(v)
        if not v:
            raise ValueError("Keterangan wajib diisi.")
        return v

    @field_validator("parent_id")
    @classmethod
    def _parent(cls, v: str | None) -> str | None:
        v = (v or "").strip().upper()
        return v or None


class WorkUnitUpdate(BaseModel):
    description: str = Field(min_length=1, max_length=200)
    parent_id: str | None = Field(default=None, max_length=50)
    updated_by: str | None = None

    @field_validator("description")
    @classmethod
    def _desc(cls, v: str) -> str:
        v = _clean(v)
        if not v:
            raise ValueError("Keterangan wajib diisi.")
        return v

    @field_validator("parent_id")
    @classmethod
    def _parent(cls, v: str | None) -> str | None:
        v = (v or "").strip().upper()
        return v or None


class DeactivateBody(BaseModel):
    nonactive_date: date
    updated_by: str | None = None


class ActorBody(BaseModel):
    updated_by: str | None = None
