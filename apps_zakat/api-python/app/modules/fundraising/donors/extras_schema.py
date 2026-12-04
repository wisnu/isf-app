from __future__ import annotations

from pydantic import BaseModel


class GenerateNpwzBody(BaseModel):
    force: bool = False
    # Identitas pelaku diisi BFF dari session (bukan dari client).
    user_id: str | None = None


class InactivationProcessBody(BaseModel):
    cutoff_date: str  # ISO YYYY-MM-DD
    expected_count: int
    user_id: str | None = None
