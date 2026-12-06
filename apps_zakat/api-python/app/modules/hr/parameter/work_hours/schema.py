from __future__ import annotations

import re

from pydantic import BaseModel, field_validator

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


class WorkHoursBody(BaseModel):
    start_time: str
    end_time: str
    updated_by: str | None = None

    @field_validator("start_time", "end_time")
    @classmethod
    def _time(cls, v: str) -> str:
        v = (v or "").strip().replace(".", ":")
        if not _TIME_RE.fullmatch(v):
            raise ValueError("Format jam harus HH:MM (00:00–23:59).")
        return v
