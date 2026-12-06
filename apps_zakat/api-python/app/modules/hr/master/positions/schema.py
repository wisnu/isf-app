from __future__ import annotations

import re

from pydantic import BaseModel, Field, field_validator

from app.modules.hr.master.work_units.schema import ActorBody, DeactivateBody  # noqa: F401

_CODE_RE = re.compile(r"^[A-Za-z0-9_-]{1,50}$")


class PositionCreate(BaseModel):
    position_id: str = Field(max_length=50)
    description: str = Field(min_length=1, max_length=200)
    updated_by: str | None = None

    @field_validator("position_id")
    @classmethod
    def _id(cls, v: str) -> str:
        v = v.strip().upper()
        if not _CODE_RE.fullmatch(v):
            raise ValueError("Kode jabatan hanya boleh huruf, angka, '-' atau '_'.")
        return v

    @field_validator("description")
    @classmethod
    def _desc(cls, v: str) -> str:
        v = " ".join((v or "").split())
        if not v:
            raise ValueError("Keterangan wajib diisi.")
        return v


class PositionUpdate(BaseModel):
    description: str = Field(min_length=1, max_length=200)
    updated_by: str | None = None

    @field_validator("description")
    @classmethod
    def _desc(cls, v: str) -> str:
        v = " ".join((v or "").split())
        if not v:
            raise ValueError("Keterangan wajib diisi.")
        return v
