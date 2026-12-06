from __future__ import annotations

from pydantic import BaseModel, field_validator


class AssignBody(BaseModel):
    work_unit_id: str
    position_id: str
    updated_by: str | None = None

    @field_validator("work_unit_id", "position_id")
    @classmethod
    def _norm(cls, v: str) -> str:
        v = (v or "").strip().upper()
        if not v:
            raise ValueError("Wajib diisi.")
        return v
